"""One-platform release publisher; never reads or modifies four-artifacts.json.

Windows publishes the verified small MSI alongside the canonical product ZIP
inside an offline download bundle. The application ZIP is stored, not recompressed.
"""
# CINTERFORGE SOURCE HEADER — host/lifecycle/target_publish.py
# PURPOSE: Selects validated distribution destinations/channels and verifies their release inputs.
# OWNERSHIP: This authored source is part of one canonical Terminal runtime.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# KEY CLASSES / METHODS:
#   _sha: Handle sha through this component's established interfaces.
#   _zip_contains_msi: Verify the actual uncompressed MSI bytes, not just the ZIP CRC/header.
#   package_msi_zip: Wrap a verified MSI in its own browser-downloadable ZIP, atomically.
#   _reusable: Use the small committed remote manifest only when object age/size agrees.
#   _publish_files: Publish publish files for this module.
#   publish: Prepare/publish one app; Windows also publishes its verified MSI ZIP.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
from __future__ import annotations

from datetime import datetime
import hashlib
import json
import os
import re
from pathlib import Path
import tempfile
from zipfile import BadZipFile, ZIP_STORED, ZipFile

SCHEMA = 'cinterforge.terminal.scoped-distribution.v1'
TARGETS = ('mac', 'linux', 'win', '68k', 'devtools')
MSI_NAME = 'CinterForgeTerminal-win.msi'
MSI_ZIP_NAME = 'CinterForgeTerminal-win-msi.zip'
WINDOWS_PAYLOAD_NAME = 'CinterForgeTerminal-win.zip'


def _sha(path: Path) -> str:
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _installer_members(*, sha256: str, size: int, cabinets: dict | None = None, payload: dict | None = None) -> dict:
    """Current ZIP-backed installer, with read-only legacy receipt verification."""
    if cabinets is not None and not isinstance(cabinets, dict):
        raise ValueError('Invalid Windows cabinet inventory')
    members = {MSI_NAME: {'sha256': sha256, 'bytes': size}}
    if payload is not None:
        if cabinets or not isinstance(payload, dict) or payload.get('filename') != WINDOWS_PAYLOAD_NAME:
            raise ValueError('Invalid canonical Windows installer payload receipt')
        members[WINDOWS_PAYLOAD_NAME] = payload
    for name, detail in (cabinets or {}).items():
        if not re.fullmatch(r'cf[0-9]{6}\.cab', name):
            raise ValueError('Unsafe Windows cabinet filename: ' + str(name))
        members[name] = detail
    for detail in members.values():
        if (not isinstance(detail, dict) or
                not re.fullmatch(r'[0-9a-f]{64}', str(detail.get('sha256', ''))) or
                type(detail.get('bytes')) is not int or detail['bytes'] <= 0):
            raise ValueError('Invalid Windows installer member receipt')
    return members


def _zip_contains_msi(archive: Path, *, sha256: str, size: int,
                      cabinets: dict | None = None, payload: dict | None = None) -> bool:
    """Verify the MSI and exact canonical ZIP bytes (or a historical receipt)."""
    if not archive.is_file() or archive.is_symlink():
        return False
    try:
        expected = _installer_members(sha256=sha256, size=size, cabinets=cabinets, payload=payload)
        with ZipFile(archive, 'r') as bundle:
            if len(bundle.namelist()) != len(expected) or set(bundle.namelist()) != set(expected):
                return False
            for name, detail in expected.items():
                if bundle.getinfo(name).file_size != detail['bytes']:
                    return False
                digest = hashlib.sha256(); extracted = 0
                with bundle.open(name) as stream:
                    for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
                        digest.update(block); extracted += len(block)
                if extracted != detail['bytes'] or digest.hexdigest() != detail['sha256']:
                    return False
            return True
    except (BadZipFile, EOFError, OSError, ValueError, TypeError, KeyError, RuntimeError):
        return False


def seal_msi_bundle(root: Path, msi: Path, installer: dict) -> dict:
    """Promote a complete, verified installer ZIP from one candidate directory."""
    expected = _installer_members(sha256=installer['sha256'], size=installer['bytes'],
                                  payload=installer['payload'])
    root.mkdir(parents=True, exist_ok=True)
    destination = root / MSI_ZIP_NAME
    for name, detail in expected.items():
        source = msi if name == MSI_NAME else root / name
        if (not source.is_file() or source.is_symlink() or
                source.stat().st_size != detail['bytes'] or _sha(source) != detail['sha256']):
            raise RuntimeError('Windows installer member changed: ' + name)
    fd, tmp_name = tempfile.mkstemp(prefix='WindowsInstaller-', suffix='.zip.part', dir=root)
    os.close(fd); pending = Path(tmp_name)
    try:
        with ZipFile(pending, 'w', compression=ZIP_STORED, allowZip64=True) as bundle:
            for name in expected:
                bundle.write(msi if name == MSI_NAME else root / name, arcname=name)
        if not _zip_contains_msi(pending, sha256=installer['sha256'], size=installer['bytes'],
                                 payload=installer['payload']):
            raise RuntimeError('New offline Windows installer ZIP failed verification')
        os.replace(pending, destination)
    finally:
        pending.unlink(missing_ok=True)
    return {'bytes': destination.stat().st_size, 'sha256': _sha(destination)}


def package_msi_zip(builds: Path, installer: dict) -> dict:
    """Return the verified offline MSI and canonical ZIP bundle."""
    if installer.get('filename') != MSI_NAME or not installer.get('release'):
        raise RuntimeError('Expected a verified Windows MSI packaging receipt')
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    source = root / MSI_NAME; destination = root / MSI_ZIP_NAME
    expected_sha = installer.get('sha256'); expected_size = installer.get('bytes')
    payload = installer['payload']
    _installer_members(sha256=expected_sha, size=expected_size, payload=payload)
    if (not source.is_file() or source.is_symlink() or
            source.stat().st_size != expected_size or _sha(source) != expected_sha):
        raise RuntimeError('Windows MSI changed after compiler verification; refusing ZIP')
    if (not destination.is_file() or destination.is_symlink() or
            destination.stat().st_size != installer.get('bundle_bytes') or
            _sha(destination) != installer.get('bundle_sha256') or
            not _zip_contains_msi(destination, sha256=expected_sha, size=expected_size, payload=payload)):
        raise RuntimeError('Complete offline Windows installer ZIP missing or changed')
    return {'filename': MSI_ZIP_NAME, 'release': installer['release'],
            'bytes': destination.stat().st_size, 'sha256': installer['bundle_sha256'],
            'msi_sha256': expected_sha, 'payload': payload}


def _reusable(cfg: dict, prefix: str, remote: dict, manifest: str,
              expected: dict[str, dict]) -> set[str]:
    """Use the small committed remote manifest only when object age/size agrees."""
    from host.publishing import cloudflare_r2_sync as r2
    descriptor = remote.get(manifest, {})
    if not 0 < int(descriptor.get('size', -1)) < 1024 * 1024:
        return set()
    try:
        timestamp = datetime.fromisoformat(descriptor['last_modified'].replace('Z', '+00:00'))
        _, _, data = r2._request(cfg, 'GET', key=f'{prefix}/{manifest}')
        if len(data) != descriptor['size']:
            return set()
        doc = json.loads(data)
        if doc.get('schema') != SCHEMA:
            return set()
        verified = set()
        for name, detail in expected.items():
            current = remote.get(name, {})
            if (doc.get('artifacts', {}).get(name) == detail and
                    current.get('size') == detail['bytes'] and
                    datetime.fromisoformat(current['last_modified'].replace('Z', '+00:00')) < timestamp):
                verified.add(name)
        return verified
    except (KeyError, TypeError, ValueError, OSError):
        return set()


def _publish_files(builds: Path, *, channel: str, target: str, files: dict[str, Path],
                   document: dict, config: Path | None = None) -> dict:
    from host.lifecycle.universal_package import _cloudflare_config, _publish_destination, _public_http_attempt
    from host.publishing import cloudflare_r2_sync as r2
    if channel not in ('dryrun', 'internal', 'beta', 'release'):
        raise ValueError('Invalid Publish channel: ' + channel)
    if channel == 'dryrun':
        connections = {}
        for destination in ('internal', 'release'):
            cfg = _cloudflare_config(config, channel=destination)
            _, prefix = _publish_destination(destination)
            r2._list_remote(cfg, prefix)
            connections[destination] = cfg['bucket']
        print(f'[TERMINAL PUBLISH] DRY RUN {target}: package(s) verified, 0 uploads', flush=True)
        return {'channel': channel, 'target': target, 'connections': connections, 'uploaded': False}
    if os.environ.get('CINTERFORGE_SETUP_DISABLE_UPLOADS') == '1':
        raise RuntimeError('Publishing disabled on Setup/test machine')
    cfg = _cloudflare_config(config, channel=channel)
    r2._cache_purge_settings(cfg)
    provider, prefix = _publish_destination(channel)
    remote = r2._list_remote(cfg, prefix)
    manifest_name = f'{target}-artifacts.json'
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    root.mkdir(parents=True, exist_ok=True)
    (builds / 'Intermediates/CinterForgeTerminal').mkdir(parents=True, exist_ok=True)
    manifest = root / manifest_name
    # This manifest is distinct from four-artifacts.json. A scoped run can
    # never accidentally replace the production all-platform release index.
    document['schema'] = SCHEMA
    document['channel'] = channel
    manifest.write_text(json.dumps(document, sort_keys=True, indent=2) + '\n', encoding='utf-8')
    reusable = _reusable(cfg, prefix, remote, manifest_name, document['artifacts'])
    for name, path in files.items():
        if name in reusable:
            print(f'[TERMINAL PUBLISH] {target}: remote verified, reusing {name}', flush=True)
            continue
        r2._put_file(cfg, f'{prefix}/{name}', path)
        # Download only changed artifacts. Local receipt may not mark them
        # as verified before the authenticated round trip completes.
        with tempfile.TemporaryDirectory(prefix=f'{target}-publish-',
                                         dir=builds / 'Intermediates/CinterForgeTerminal') as tmp:
            checked = Path(tmp) / name
            r2._get_file(cfg, f'{prefix}/{name}', checked,
                         expected_size=document['artifacts'][name]['bytes'])
            if _sha(checked) != document['artifacts'][name]['sha256']:
                raise RuntimeError('R2 roundtrip SHA-256 mismatch: ' + name)
    # Manifest is the commit record and must be uploaded *last*.
    r2._put_file(cfg, f'{prefix}/{manifest_name}', manifest)
    _, _, payload = r2._request(cfg, 'GET', key=f'{prefix}/{manifest_name}')
    if hashlib.sha256(payload).hexdigest() != _sha(manifest):
        raise RuntimeError('R2 manifest roundtrip SHA-256 mismatch: ' + manifest_name)
    r2.purge_bucket_cache(cfg)
    urls = {}
    if provider == 'public':
        base = 'https://cinterforge.ucreg.io'
        for name, detail in document['artifacts'].items():
            url = f'{base}/{prefix}/{name}'
            _public_http_attempt(name, url, detail['bytes'])
            urls[name] = url
        _public_http_attempt('manifest', f'{base}/{prefix}/{manifest_name}',
                             manifest.stat().st_size, _sha(manifest))
    print(f'[TERMINAL PUBLISH] {target}: verified scoped publication to {cfg["bucket"]}/{prefix}',
          flush=True)
    return {'channel': channel, 'target': target, 'bucket': cfg['bucket'],
            'prefix': prefix, 'artifacts': document['artifacts'], 'public_urls': urls,
            'roundtrip': 'sha256-verified'}


def publish(builds: Path, *, target: str, channel: str = 'dryrun',
            release: str | None = None, config: Path | None = None) -> dict:
    """Publish one staged application target; 68K is a raw HFS disk, not a ZIP."""
    from host.lifecycle import universal_package as up
    from host.lifecycle.unpacked_release import _load, prepare_publish_packages
    if target not in TARGETS:
        raise ValueError('Expected mac|win|linux|68k scoped Publish')
    builds = builds.resolve(strict=True)
    release = release or up.HOST_RELEASE
    if target == '68k':
        # The native 68K APPL lives inside this directly mountable HFS disk.
        # It is *not* an Assets pack, DevTools archive or compressed ZIP.
        from host.infinitemac.launcher_setup import IMAGE_NAME, verify_staged
        staged = verify_staged(builds)
        image = Path(staged['image'])
        artifacts = {IMAGE_NAME: {'sha256': staged['sha256'],
                                  'bytes': staged['bytes'],
                                  'source_sha256': staged['source_sha256']}}
        return _publish_files(builds, channel=channel, target=target,
                              files={IMAGE_NAME: image},
                              document={'release': release, 'target': target,
                                        'artifacts': artifacts}, config=config)
    if target == 'devtools':
        return publish_devtools(builds, channel=channel, release=release, config=config)
    # Public Mac signing must fail before a 1GB Windows/SDK archive is built.
    if target == 'mac' and channel in ('beta', 'release'):
        identity = os.environ.get('CINTER_MAC_SIGN_IDENTITY', '').strip()
        if not identity:
            raise RuntimeError('Public macOS Publish requires a usable Developer ID Application identity/private key')
    report = prepare_publish_packages(builds, release=release, targets=(target,),
                                      # Keep local compression reuse separate from the
                                      # published R2 manifest's different schema.
                                      receipt_name=f'{target}-packages.json',
                                      notarize=channel in ('beta', 'release'))
    entry = report['artifacts'][target]
    filename = up.artifact_filename(target)
    output = builds / 'Applications/CinterForgeTerminal/Distribution' / filename
    files = {filename: output}
    if target == 'mac' and channel in ('beta', 'release'):
        up._require_notarized_mac_release(output, builds)
    artifacts = {filename: {'sha256': entry['sha256'], 'bytes': entry['bytes'],
                            'build_fingerprint': entry['build_fingerprint']}}
    if entry.get('build_created_ms'):
        artifacts[filename]['build_created_ms'] = entry['build_created_ms']
    if target == 'win':
        # The separately verified MSI ZIP is an additional published artifact.
        # Never upload the bare .msi; preserve the normal Windows product ZIP.
        installer = report['installers']['win-msi']
        installer_name = installer['filename']
        files[installer_name] = builds / 'Applications/CinterForgeTerminal/Distribution' / installer_name
        artifacts[installer_name] = {
            'sha256': installer['sha256'], 'bytes': installer['bytes'],
            'contains': MSI_NAME, 'msi_sha256': installer['msi_sha256'],
            'payload': installer['payload'], 'msi_bytes': installer['msi_bytes']}
    return _publish_files(builds, channel=channel, target=target, files=files,
                          document={'release': release, 'target': target,
                                    'artifacts': artifacts}, config=config)



def publish_devtools(builds: Path, *, channel: str = 'dryrun', component: str = 'all',
                     release: str | None = None, config: Path | None = None) -> dict:
    """Package the existing tested inputs by component, not a universal ZIP."""
    from host.lifecycle import universal_package as up
    from host.lifecycle.unpacked_release import (_load, _source, _fingerprint,
                                                 _atomic_json, require_devtools_test)
    from webapp.runtime.CinterForgePaths import DEVTOOLS_COMPONENTS, devtools_component
    if component not in (*DEVTOOLS_COMPONENTS, 'all'):
        raise ValueError('Unknown DevTools component: ' + component)
    release = release or up.HOST_RELEASE
    require_devtools_test(builds)
    entries = _load(builds, release, devtools=True)['targets']['devtools']['files']
    groups = {name: {} for name in DEVTOOLS_COMPONENTS}
    for name, detail in entries.items():
        groups[devtools_component(name)][name] = detail
    selected = DEVTOOLS_COMPONENTS if component == 'all' else (component,)
    if any(not groups[name] for name in selected):
        raise RuntimeError('Empty tested DevTools component: ' + ', '.join(
            name for name in selected if not groups[name]))
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    reports = {}
    # Seal each ZIP from the existing verified Build inventory. A scoped
    # publish never changes another component's manifest or archive.
    for name in selected:
        target = 'devtools-' + name
        filename = 'CinterForgeTerminal-' + target + '.zip'
        path = root / filename
        receipt = root / (target + '-packages.json')
        files = groups[name]
        fingerprint = _fingerprint({key: [value['sha256'], value['mode']]
                                    for key, value in files.items()})
        old = json.loads(receipt.read_text()) if receipt.is_file() else {}
        if (old.get('release') == release and old.get('build_fingerprint') == fingerprint
                and path.is_file() and not path.is_symlink()
                and path.stat().st_size == old.get('bytes') and _sha(path) == old.get('sha256')):
            artifact = old
            print(f'[DEVTOOLS PUBLISH] {name}: reusing verified ZIP', flush=True)
        else:
            inputs = {key: _source(builds, key, value, 'devtools') for key, value in files.items()}
            artifact = up._write_release_zip(path, inputs, target='devtools', release=release,
                                             root='DevTools')
            artifact.update(release=release, build_fingerprint=fingerprint)
            _atomic_json(receipt, artifact)
        detail = {key: artifact[key] for key in ('sha256', 'bytes', 'build_fingerprint')}
        reports[name] = _publish_files(builds, channel=channel, target=target,
                                       files={filename: path}, config=config,
                                       document={'release': release, 'target': target,
                                                 'artifacts': {filename: detail}})
    return {**reports[selected[-1]], 'target': 'devtools', 'components': reports}

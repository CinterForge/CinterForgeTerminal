"""Unpacked CinterForgeTerminal release lifecycle.

Setup alone hydrates verified published archives. Build captures exactly four
uncompressed file inventories under sibling Builds. Stage copies those files
straight into Steam (no archive operations). Publish alone creates the Mac DMG and three ZIPs.

The inventories refer to immutable Build-produced files and snapshot small
source-authored resources into Builds; they do not duplicate the multi-GB SDK.
"""
# CINTERFORGE SOURCE HEADER — host/lifecycle/unpacked_release.py
# PURPOSE: Records immutable unpacked build receipts, validates content hashes, then assembles release packages during Publish only.
# OWNERSHIP: This authored source is part of one canonical Terminal runtime.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# KEY CLASSES / METHODS:
#   _up: Handle up through this component's established interfaces.
#   _safe_builds: Handle safe builds through this component's established interfaces.
#   _fingerprint: Handle fingerprint through this component's established interfaces.
#   _stat: Handle stat through this component's established interfaces.
#   _sha: Handle sha through this component's established interfaces.
#   _atomic_json: Handle atomic json through this component's established interfaces.
#   _built_receipt: Handle built receipt through this component's established interfaces.
#   _load: Load load for this module.
#   _safe_name: Handle safe name through this component's established interfaces.
#   _source: Handle source through this component's established interfaces.
#   ...and 11 additional internal entry points; see their local documentation.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
from __future__ import annotations

from webapp.runtime.CinterForgePaths import application_root

import hashlib
import json
import os
import re
import shutil
import stat
import tempfile
import time
import plistlib
from pathlib import Path
from typing import Any

BUILT_SCHEMA = 'cinterforge.terminal.unpacked-build.v1'


def _up():
    from host.lifecycle import universal_package
    return universal_package


def _safe_builds(builds: Path) -> Path:
    builds = builds.resolve(strict=True)
    if builds.name != 'Builds' or not builds.is_dir() or builds.is_symlink():
        raise RuntimeError('Unpacked lifecycle requires the existing sibling Builds directory')
    return builds


def _fingerprint(obj: Any) -> str:
    return hashlib.sha256(json.dumps(obj, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _stat(path: Path) -> list[int]:
    info = path.stat()
    return [info.st_size, info.st_mtime_ns, info.st_ctime_ns]


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as src:
        for data in iter(lambda: src.read(4 * 1024 * 1024), b''):
            digest.update(data)
    return digest.hexdigest()


def _atomic_json(path: Path, record: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, filename = tempfile.mkstemp(prefix='Receipt-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(record, out, indent=2, sort_keys=True)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
        Path(filename).replace(path)
    finally:
        Path(filename).unlink(missing_ok=True)


def _built_receipt(builds: Path, release: str, *, devtools: bool = False) -> Path:
    return builds / 'Applications/CinterForgeTerminal/Distribution' / ('devtools-built.json' if devtools else 'four-built.json')


def _load(builds: Path, release: str, *, devtools: bool = False) -> dict:
    up = _up()
    path = _built_receipt(builds, release, devtools=devtools)
    if path.is_symlink() or not path.is_file():
        raise FileNotFoundError('Run ./Cinter build ' + ('devtools' if devtools else 'all') + ' before Stage or Publish: ' + str(path))
    record = json.loads(path.read_text('utf-8'))
    if (record.get('schema') != BUILT_SCHEMA or record.get('release') != release or
            (not record.get('targets') or
             not set(record['targets']) <= set(up.FOUR_TARGETS))):
        raise RuntimeError('Incomplete unpacked Build receipt')
    if devtools:
        if set(record['targets']) != {'devtools'}:
            raise RuntimeError('Invalid independent DevTools Build receipt')
    else:
        # Older combined app receipts may contain a DevTools entry. Never
        # carry it into the application Build, Stage or Publish.
        record['targets'].pop('devtools', None)
        if not record['targets']:
            raise RuntimeError('No application Build targets in receipt')
    return record


def _safe_name(name: str, target: str) -> None:
    root = _up().APP_ROOTS[target]
    path = Path(name)
    if (not isinstance(name, str) or not name.startswith(root + '/') or
            '..' in path.parts or '\\' in name or path.is_absolute() or
            _up()._python_cache_member(name) or '/Servers/Bedrock/' in name):
        raise RuntimeError('Unsafe unpacked release path: ' + str(name))


def _source(builds: Path, name: str, data: dict, target: str, *, verify: bool = False) -> Path:
    _safe_name(name, target)
    source = Path(data['source'])
    if source.is_symlink() or not source.is_file():
        raise FileNotFoundError('Unpacked Build input missing: ' + str(source))
    real = source.resolve(strict=True)
    if not (real.is_relative_to(builds) or (target == 'devtools' and
            real.is_relative_to(application_root() / 'Toolchains'))):
        raise RuntimeError('Stage/Publish input escaped canonical Builds: ' + str(real))
    current_stat = _stat(real)
    if current_stat != data['stat']:
        # st_ctime_ns changes when metadata changes without touching bytes.
        # Preserve the verified Build when its content hash still matches.
        actual_sha = _sha(real)
        if actual_sha != data['sha256']:
            raise RuntimeError('Build input contents changed after Build: ' + name +
                               '; expected SHA-256 ' + data['sha256'] +
                               ', actual SHA-256 ' + actual_sha +
                               '; rebuild before Stage/Publish')
        print('[TERMINAL RELEASE] Build input metadata changed but SHA-256 matches: ' + name,
              flush=True)
    elif verify and _sha(real) != data['sha256']:
        raise RuntimeError('Build input SHA-256 mismatch: ' + name)
    return real


def _snapshot_authored(builds: Path, target: str, name: str, value: Path | bytes) -> Path:
    """Only copy authored files outside Builds or generated short byte assets."""
    prepared = builds / 'Applications/CinterForgeTerminal/Prepared/Authored' / target / name
    if prepared.is_symlink():
        raise RuntimeError('Unsafe Build authored snapshot: ' + str(prepared))
    # Preserve unchanged source snapshots and their timestamps. Rewriting all
    # authored inputs for one changed JS/Python file makes Stage think every
    # managed file has changed on each Xcode Run.
    if prepared.is_file():
        target_mode = _up()._release_file_mode(name, value)
        if (prepared.stat().st_mode & 0o777) == target_mode:
            expected = (hashlib.sha256(value).hexdigest() if isinstance(value, bytes)
                        else _sha(value))
            if prepared.stat().st_size == (len(value) if isinstance(value, bytes) else value.stat().st_size) and _sha(prepared) == expected:
                return prepared
    prepared.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='Input-', dir=prepared.parent)
    try:
        with os.fdopen(fd, 'wb') as dst:
            if isinstance(value, bytes):
                dst.write(value)
            else:
                with value.open('rb') as src:
                    shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
        Path(tmp).chmod(_up()._release_file_mode(name, value))
        Path(tmp).replace(prepared)
    finally:
        Path(tmp).unlink(missing_ok=True)
    return prepared


def _input_identity(assets: dict[str, Path | bytes], target: str) -> dict:
    identity = {}
    for name, value in sorted(assets.items()):
        _safe_name(name, target)
        if isinstance(value, bytes):
            identity[name] = ['bytes', len(value), hashlib.sha256(value).hexdigest()]
        else:
            if not value.is_file():
                raise FileNotFoundError('Required Build input missing: ' + str(value))
            identity[name] = [str(value.resolve()), *_stat(value)]
    if target == 'mac':
        identity['@signing'] = [os.environ.get('CINTER_MAC_SIGN_IDENTITY', '') or 'ad-hoc',
                                os.environ.get('CINTER_MAC_NOTARY_PROFILE', ''),
                                'unified-public-signing-frameworks-v2']
    return identity


def build_four(builds: Path, *, release: str | None = None,
               targets: tuple[str, ...] | None = None) -> dict:
    """Capture verified unpacked Build outputs; never ZIP or unzip."""
    up = _up()
    release = release or up.HOST_RELEASE
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', release):
        raise ValueError('Invalid release identifier')
    builds = _safe_builds(builds)
    selected = targets or up.APP_TARGETS
    if not selected or len(set(selected)) != len(selected) or not set(selected) <= set(up.FOUR_TARGETS):
        raise ValueError('Invalid unpacked Build target selection')
    sdk = selected == ('devtools',)
    if 'devtools' in selected and not sdk:
        raise ValueError('DevTools Build must be independent of applications')
    previous = {}
    try:
        previous = _load(builds, release, devtools=sdk)
    except (FileNotFoundError, ValueError, RuntimeError, KeyError):
        pass
    # Rebuild only requested targets; a partial Build must not invalidate
    # another target's valid prior receipt or fabricate that target's result.
    target_records: dict[str, dict] = (dict(previous.get('targets', {}))
                                      if not sdk and set(selected) != set(up.APP_TARGETS) else {})
    for target in selected:
        print(f'[TERMINAL BUILD] Gathering unpacked {target} inputs...', flush=True)
        assets = up._devtools_assets(builds) if target == 'devtools' else up._app_assets(builds, target, release)
        up._require_terminal_resource_pack(assets, target, release)
        if target == 'win':
            up._require_windows_discovery(assets, release)
        identity = _fingerprint(_input_identity(assets, target))
        old = previous.get('targets', {}).get(target, {})
        if (old.get('input_identity') == identity and old.get('files') and
                (target == 'devtools' or old.get('build_created_ms'))):
            try:
                for name, detail in old['files'].items():
                    _source(builds, name, detail, target)
                if target == 'mac':
                    signed_parent = builds / 'Applications/CinterForgeTerminal/Prepared/MacSigned/MacSignedRelease'
                    _check_mac_topology(signed_parent, old['framework_links'])
                target_records[target] = old
                print(f'[TERMINAL BUILD] {target} unchanged; reusing unpacked Build inputs', flush=True)
                continue
            except (OSError, RuntimeError, ValueError, KeyError):
                pass
        build_created_ms = time.time_ns() // 1_000_000
        if target == 'mac':
            if not assets or not all(isinstance(value, Path) for value in assets.values()):
                raise RuntimeError('Mac Build requires a complete staged application file inventory')
            # Sign a filtered, complete release bundle once IN BUILD, not Stage
            # or Publish; Stage uses the verified seal verbatim.
            signed_root = builds / 'Applications/CinterForgeTerminal/Prepared/MacSigned'
            signed_root.mkdir(parents=True, exist_ok=True)
            plist_name = up.APP_ROOTS['mac'] + '/Contents/Info.plist'
            plist = plistlib.loads(assets[plist_name].read_bytes())
            plist['CinterForgeBuildCreatedMS'] = build_created_ms
            assets[plist_name] = plistlib.dumps(plist)
            assets = up._signed_mac_zip_assets(assets, signed_root, notarize=False)
        elif target != 'devtools':
            manifest_name = up.APP_ROOTS[target] + '/InstallManifest.json'
            manifest = json.loads(assets[manifest_name])
            manifest['build_created_ms'] = build_created_ms
            assets[manifest_name] = (json.dumps(manifest, indent=2, sort_keys=True) + '\n').encode()
        entries: dict[str, dict] = {}
        for name, value in sorted(assets.items()):
            if isinstance(value, Path) and (value.resolve(strict=True).is_relative_to(builds) or
                    (target == 'devtools' and value.resolve(strict=True).is_relative_to(application_root() / 'Toolchains'))):
                source = value.resolve(strict=True)
            else:
                source = _snapshot_authored(builds, target, name, value)
            entries[name] = {'source': str(source), 'sha256': _sha(source),
                             'bytes': source.stat().st_size,
                             'mode': up._release_file_mode(name, value),
                             'stat': _stat(source)}
        content = {k: [v['sha256'], v['mode']] for k,v in entries.items()}
        topology = {}
        if target == 'mac':
            from host.mac.mac_app import framework_link_inventory
            signed = signed_root / 'MacSignedRelease' / up.APP_ROOTS[target]
            topology = framework_link_inventory(signed)
        fingerprint = _fingerprint({'files': content, 'framework_links': topology}
                                   if target == 'mac' else content)
        target_records[target] = {'input_identity': identity, 'fingerprint': fingerprint,
                           'bytes': sum(item['bytes'] for item in entries.values()),
                           'file_count': len(entries), 'files': entries}
        if target != 'devtools':
            target_records[target]['build_created_ms'] = build_created_ms
        if target == 'mac':
            target_records[target]['framework_links'] = topology
        print(f'[TERMINAL BUILD] {target}: {len(entries)} unpacked files; '
              f'{target_records[target]["bytes"] / 1048576:.1f} MiB, no ZIP', flush=True)
    output = {'schema': BUILT_SCHEMA, 'release': release, 'targets': target_records,
              'bedrock': 'excluded-until-app-eula-acceptance'}
    _atomic_json(_built_receipt(builds, release, devtools=sdk), output)
    return {'schema': BUILT_SCHEMA, 'release': release,
            'artifacts': {target: {'bytes': data['bytes'], 'files': data['file_count'],
                                   'fingerprint': data['fingerprint']}
                          for target, data in target_records.items()}}


def _check_mac_topology(root: Path, expected: dict[str, str]) -> None:
    from host.mac.mac_app import framework_link_inventory
    app = root / _up().APP_ROOTS['mac']
    if framework_link_inventory(app) != expected:
        raise RuntimeError('Installed Mac framework link topology differs from Build: ' + str(app))


def _installed_state(root: Path, files: dict, *, framework_links: dict | None = None) -> str | None:
    # Receipt compares permissions as well as file metadata. Execute-bit drift
    # must force the existing Stage repair path even when a filesystem reports
    # no useful timestamp change.
    if framework_links is not None:
        try:
            _check_mac_topology(root, framework_links)
        except (OSError, RuntimeError):
            return None
    state = {}
    for name in files:
        path = root / name
        if (framework_links is None and path.is_symlink()) or not path.is_file():
            return None
        info = path.stat()
        state[name] = [info.st_size, info.st_mtime_ns, info.st_ctime_ns,
                       stat.S_IMODE(info.st_mode)]
    return _fingerprint(state)


def _copy_verified(source: Path, dest: Path, detail: dict) -> None:
    dest.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix='Staging-', dir=dest.parent)
    try:
        with os.fdopen(fd, 'wb') as out, source.open('rb') as inp:
            digest = hashlib.sha256()
            for data in iter(lambda: inp.read(4*1024*1024), b''):
                out.write(data)
                digest.update(data)
        if digest.hexdigest() != detail['sha256']:
            raise RuntimeError('Build input changed during Stage: ' + str(source))
        Path(tmp).chmod(detail['mode'])
        os.replace(tmp, dest)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _mac_install(builds: Path, root: Path, files: dict, *, target: str,
                 framework_links: dict[str, str]) -> int:
    """Same-volume atomic app replacement with rollback, but no archive step."""
    up = _up()
    app_name = up.APP_ROOTS['mac']
    up._recover_interrupted_mac_stage(root, app_name, builds)
    candidate = Path(tempfile.mkdtemp(prefix='Copy-mac-', dir=root))
    current, backup = root / app_name, root / (app_name + '.previous-stage')
    moved = False
    promoted = False
    try:
        for name, detail in files.items():
            _copy_verified(_source(builds, name, detail, target), candidate / name, detail)
        # The regular-file inventory carries the bytes of each alias. Restore
        # the exact Build topology before verifying the untouched signature.
        from host.mac.mac_app import restore_framework_layouts
        restore_framework_layouts(candidate / app_name)
        _check_mac_topology(candidate, framework_links)
        if __import__('platform').system() == 'Darwin':
            from host.mac.mac_app import _verify_signature
            _verify_signature(candidate / app_name)
        if current.exists() or current.is_symlink():
            if current.is_symlink() or not current.is_dir():
                raise RuntimeError('Unsafe existing signed app destination')
            current.replace(backup)
            moved = True
        (candidate / app_name).replace(current)
        promoted = True
        if __import__('platform').system() == 'Darwin':
            from host.mac.mac_app import _verify_signature
            _verify_signature(current)
        if moved:
            # The promoted application is already signature-verified.  A live
            # process can still create files in the renamed old bundle while
            # rmtree walks it (macOS ENOTEMPTY, often on its Builds folder).
            # Cleanup is not part of the install transaction: never roll back
            # a verified new app to a potentially partially deleted backup.
            # Preserve whatever remains for the existing interrupted-Stage
            # recovery path on the next Stage run.
            try:
                shutil.rmtree(backup)
            except OSError as error:
                print('[TERMINAL STAGE] WARNING: verified Mac app installed, '
                      'but obsolete previous-stage cleanup was incomplete; '
                      f'backup retained at {backup}: {error}', flush=True)
        return len(files)
    except BaseException:
        if moved and backup.is_dir() and not backup.is_symlink():
            if promoted and current.is_dir() and not current.is_symlink():
                current.replace(candidate / app_name)
            if not current.exists():
                backup.replace(current)
        raise
    finally:
        shutil.rmtree(candidate, ignore_errors=True)


def _activate_staged_setup_devtools(builds: Path, steam: Path) -> None:
    """Select Setup-owned DevTools once; never override an explicit install.

    Stage mac copies the native app to the CinterForge root but never moves Toolchains or the
    managed VM. The selection is a small durable configuration file under the
    native Settings directory. `devtools install <path/to/source>` may later select
    ANY other explicit Source folder, and subsequent stages must preserve it.
    """
    if __import__('platform').system() != 'Darwin':
        return
    selection = steam / 'Settings/Terminal/devtools-builds.json'
    if (selection.is_symlink() or
            (selection.exists() and not selection.is_file()) or
            selection.parent.is_symlink()):
        raise RuntimeError('Unsafe installed DevTools selection: ' + str(selection))
    if selection.is_file():
        try:
            saved = json.loads(selection.read_text(encoding='utf-8'))
            if (not isinstance(saved, dict) or
                    saved.get('schema') != 'cinterforge.devtools-builds.v1' or
                    not isinstance(saved.get('builds'), str) or
                    not Path(saved['builds']).is_absolute() or
                    Path(saved['builds']).name != 'Builds'):
                raise ValueError('Invalid Source selection')
        except (OSError, ValueError, TypeError) as error:
            raise RuntimeError('Invalid installed DevTools selection: ' + str(selection)) from error
        print('[TERMINAL STAGE] Preserved selected DevTools: ' + saved['builds'] +
              ' (no VM or SDK copy)', flush=True)
        return
    # Stage only activates a verified Setup-owned developer workspace. An
    # unverified root must not become an installed app's default toolchain.
    setup_receipt = builds / 'Intermediates/CinterForgeTerminal/SetupCache/all.json'
    if setup_receipt.is_symlink():
        raise RuntimeError('Unsafe Setup DevTools receipt: ' + str(setup_receipt))
    if not setup_receipt.is_file():
        # DevTools are optional. Staging the lightweight Mac app must work
        # without them; Stage cannot provision or infer an unverified SDK.
        print('[TERMINAL STAGE] DevTools not provisioned; no Source selected', flush=True)
        return
    try:
        record = json.loads(setup_receipt.read_text(encoding='utf-8'))
        required = ('Toolchains/mac', 'Toolchains/WindowsCross', 'Toolchains/Windows',
                    'Toolchains/WebView', 'Toolchains/WebView2',
                    'Toolchains/Retro68')
        outputs = record.get('outputs')
        if (record.get('schema') != 'cinterforge.terminal.setup-dirty.v1' or
                record.get('scope') != 'all' or
                record.get('builds') != str(builds) or
                not isinstance(outputs, dict) or
                any(not isinstance(outputs.get(name), dict) or
                    not isinstance(outputs[name].get('fingerprint'), str) or
                    len(outputs[name]['fingerprint']) != 64 or
                    not isinstance(outputs[name].get('files'), int) or
                    outputs[name]['files'] < 1 for name in required)):
            raise RuntimeError('Setup all receipt does not certify the unified toolchains')
    except (OSError, ValueError, KeyError, TypeError) as error:
        raise RuntimeError('Invalid Setup DevTools receipt: ' + str(setup_receipt)) from error
    sdk = application_root() / 'Toolchains'
    required_files = ('mac/env/bin/colima', 'mac/env/bin/docker',
                      'mac/lima/bin/limactl', 'mac/qemu/bin/qemu-system-x86_64',
                      'mac/qemu/cinter-qemu-receipt.json',
                      'Windows/MSYS2/usr/bin/bash.exe',
                      'Windows/MSYS2/usr/bin/msys-2.0.dll',
                      'WindowsCross/active-image.json')
    for name in required_files:
        file = sdk / name
        if file.is_symlink() or not file.is_file():
            raise RuntimeError('Cannot select missing Setup toolchain: ' + str(file))
    _atomic_json(selection, {'schema': 'cinterforge.devtools-builds.v1',
                             'builds': str(builds)})
    os.environ['CINTER_BUILDS_ROOT'] = str(builds)
    print('[TERMINAL STAGE] DevTools selected: ' + str(sdk) +
          ' (one Setup-owned VM; no VM or SDK copy)', flush=True)


def _retired_stage_files(root: Path, files: dict, previous: dict,
                         target: str, release: str) -> list[Path]:
    """Find only obsolete Build-owned files, never arbitrary installed extras."""
    up = _up()
    retired = {up.terminal_webapp_prefix(target, release) + name
               for name in up.RETIRED_TERMINAL_WEBAPP}
    if retired.intersection(files):
        raise RuntimeError('Build contains retired Terminal report resources')
    if (previous.get('schema') == BUILT_SCHEMA and previous.get('target') == target
            and previous.get('release') == release):
        owned = previous.get('managed_files', [])
        if not isinstance(owned, list) or not all(isinstance(name, str) for name in owned):
            raise RuntimeError('Invalid Stage managed-file inventory')
        for name in owned:
            _safe_name(name, target)
        retired.update(set(owned).difference(files))
    stale = []
    for name in sorted(retired):
        _safe_name(name, target)
        path = root / name
        if target == 'mac':
            # Mac Stage replaces the complete app atomically; never unlink
            # retired paths through a native framework alias.
            if path.exists() or path.is_symlink():
                stale.append(path)
            continue
        ancestor = path.parent
        while ancestor != root:
            if ancestor.is_symlink():
                raise RuntimeError('Unsafe retired Stage directory symlink: ' + str(ancestor))
            ancestor = ancestor.parent
        if path.is_symlink():
            raise RuntimeError('Unsafe retired Stage file symlink: ' + str(path))
        if path.exists():
            if not path.is_file():
                raise RuntimeError('Retired Stage file is not a regular file: ' + str(path))
            stale.append(path)
    return stale


def stage_four(builds: Path, *, release: str | None = None,
               install_root: Path | None = None, targets: tuple[str, ...] | None = None) -> Path:
    """Install directly from Build inventory. Absolutely no ZIP reads/writes."""
    up = _up()
    release = release or up.HOST_RELEASE
    builds = _safe_builds(builds)
    record = _load(builds, release)
    selected = targets or ('mac', 'linux', 'win')
    if (not selected or not set(selected) <= {'mac', 'linux', 'win'} or
            len(set(selected)) != len(selected)):
        raise ValueError('Stage installs native apps only; DevTools live in CinterForge/Toolchains')
    steam = up.application_root_path(install_root)
    for target in selected:
        info = record['targets'][target]
        files = info['files']
        framework_links = info.get('framework_links', {}) if target == 'mac' else None
        up._require_terminal_resource_pack(files, target, release)
        root = up._installed_release_path(steam, target, release)
        if root.is_symlink():
            raise RuntimeError('Unsafe installed Stage target: ' + str(root))
        root.mkdir(parents=True, exist_ok=True)
        # Recover interrupted macOS app replacement even when its receipt
        # was clean before the crash. The old version's backup must survive.
        if target == 'mac':
            up._recover_interrupted_mac_stage(root, up.APP_ROOTS['mac'], builds)
        receipt_path = root / 'stage-receipt.json'
        try:
            previous = json.loads(receipt_path.read_text('utf-8'))
        except (OSError, ValueError, TypeError):
            previous = {}
        # The Windows Host DLL must be recorded by Build, and must be
        # present at the exact path the retail Python discovery runtime loads.
        # This also checks cached, unchanged Stages before allowing a skip.
        discovery_member = None
        if target == 'win':
            up._require_windows_discovery(files, release)
            discovery_member = up._windows_discovery_member(release)
        # Fast and complete stat-only clean check; Stage never hashes or
        # transfers the multi-GB SDK again when its installed files are intact.
        retired = _retired_stage_files(root, files, previous, target, release)
        unchanged = (not retired and
                     previous.get('build_fingerprint') == info['fingerprint'] and
                     previous.get('installed_state') == _installed_state(root, files, framework_links=framework_links))
        if unchanged and discovery_member is not None:
            staged = root / discovery_member
            unchanged = (staged.is_file() and not staged.is_symlink() and
                         _sha(staged) == files[discovery_member]['sha256'])
        if unchanged:
            # Upgrade an old receipt without recopying a clean app.
            if previous.get('managed_files') != sorted(files):
                previous['managed_files'] = sorted(files)
                _atomic_json(receipt_path, previous)
            if discovery_member is not None:
                print('[TERMINAL STAGE] PASS Windows retail Bonjour-compatible Host DLL: ' +
                      str(root / discovery_member), flush=True)
            print(f'[TERMINAL STAGE] {target} unchanged; no copy or ZIP', flush=True)
            continue
        for name, detail in files.items():
            _source(builds, name, detail, target)
        if target == 'mac':
            changed = _mac_install(builds, root, files, target=target, framework_links=framework_links)
        else:
            changed = 0
            for path in retired:
                path.unlink()
                print('[TERMINAL STAGE] Removed retired managed file: ' + str(path), flush=True)
            for name, detail in files.items():
                dest = root / name
                current = root
                for part in Path(name).parts[:-1]:
                    current = current / part
                    if current.is_symlink():
                        raise RuntimeError('Unsafe installed Stage directory symlink: ' + str(current))
                    if current.exists() and not current.is_dir():
                        raise RuntimeError('File blocks installed Stage directory: ' + str(current))
                if dest.is_symlink():
                    raise RuntimeError('Unsafe installed Stage file symlink: ' + str(dest))
                if dest.is_file() and dest.stat().st_size == detail['bytes'] and _sha(dest) == detail['sha256']:
                    # The existing bytes are already correct, but Finder,
                    # unpackers, or an earlier Stage can change POSIX execute
                    # bits. Repair *owned* Stage metadata without copying the
                    # file again, and never weaken Test's mode verification.
                    if (dest.stat().st_mode & 0o777) != detail['mode']:
                        dest.chmod(detail['mode'])
                        changed += 1
                    continue
                if dest.is_dir():
                    raise RuntimeError('Directory blocks Stage file: ' + str(dest))
                _copy_verified(_source(builds, name, detail, target), dest, detail)
                changed += 1
        state = _installed_state(root, files, framework_links=framework_links)
        if state is None:
            raise RuntimeError('Incomplete unpacked Stage: ' + target)
        if discovery_member is not None:
            staged = root / discovery_member
            if (staged.is_symlink() or not staged.is_file() or
                    _sha(staged) != files[discovery_member]['sha256']):
                raise RuntimeError('Windows Stage missing or altered its bundled mDNS DLL: ' + str(staged))
            print('[TERMINAL STAGE] PASS Windows retail Bonjour-compatible Host DLL: ' +
                  str(staged), flush=True)
        _atomic_json(receipt_path, {'schema': BUILT_SCHEMA, 'release': release,
                                     'target': target, 'build_fingerprint': info['fingerprint'],
                                     'installed_state': state, 'managed_files': sorted(files)})
        print(f'[TERMINAL STAGE] {target}: {changed} refreshed files directly from Builds', flush=True)
    # A full developer Stage activates the same Setup-owned DevTools in the
    # installed Mac app. The only write is a small selection in its Steam state.
    # Target-only stages do not implicitly change an explicit selection.
    if 'mac' in selected:
        _activate_staged_setup_devtools(builds, steam)
    # VM state has one canonical owner at CinterForge/CFTVM/T. Stage never clones,
    # modifies, starts, or stops that VM. Both developer and installed Terminal
    # resolve the same workspace after DevTools is explicitly installed.
    # Build, Stage and Test consume the Setup-provisioned toolchains unchanged.
    return steam / 'Applications'


def _check_stage_files(root: Path, files: dict[str, dict], target: str,
                       *, framework_links: dict | None = None) -> str | None:
    """Verify bytes if Stage's fast metadata receipt changed after installation.

    Staged ctime can change without a single byte changing (e.g. filesystem
    metadata/extended-attribute updates). Only use this slower content check
    when a previously written Stage stat receipt does not match. Test remains
    strictly read-only and must never repair an installation itself.

    Return a precise first mismatch for the existing lifecycle Test failure.
    """
    if framework_links is not None:
        _check_mac_topology(root, framework_links)
    for name, detail in sorted(files.items()):
        _safe_name(name, target)
        path = root / name
        if (framework_links is None and path.is_symlink()) or not path.is_file():
            return f'missing or unsafe staged file: {path}'
        # Do not trust a symlinked intermediate directory in the Steam tree.
        ancestor = path.parent
        while ancestor != root:
            if framework_links is None and ancestor.is_symlink():
                return f'unsafe staged directory symlink: {ancestor}'
            if ancestor == ancestor.parent:
                return f'staged file outside release root: {path}'
            ancestor = ancestor.parent
        observed = path.stat()
        if observed.st_size != detail['bytes']:
            return (f'{name}: size {observed.st_size} != '
                    f'Build {detail["bytes"]}')
        if (observed.st_mode & 0o777) != detail['mode']:
            return (f'{name}: permissions {oct(observed.st_mode & 0o777)} != '
                    f'Build {oct(detail["mode"])}')
        actual = _sha(path)
        if actual != detail['sha256']:
            return (f'{name}: SHA-256 {actual} != Build {detail["sha256"]}')
    return None


def status_four(builds: Path, *, release: str | None = None, install_root: Path | None = None,
                targets: tuple[str, ...] = ('mac', 'linux', 'win')) -> dict:
    up = _up()
    release = release or up.HOST_RELEASE
    builds = builds.resolve()
    try:
        record = _load(builds, release)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError):
        record = {}
    try:
        steam = up.application_root_path(install_root)
    except (OSError, RuntimeError, ValueError):
        steam = None
    states = {}
    if not targets or len(set(targets)) != len(targets) or not set(targets) <= set(up.APP_TARGETS):
        raise ValueError('Invalid Stage status targets')
    for target in targets:
        info = record.get('targets', {}).get(target, {})
        root = up._installed_release_path(steam, target, release) if steam else None
        reason = None
        receipt = {}
        if not info:
            reason = 'missing unpacked Build inventory for ' + target
        elif root is None:
            reason = 'CinterForge root could not be resolved'
        elif root.is_symlink():
            reason = 'unsafe symlink at installed Stage release root: ' + str(root)
        else:
            try:
                receipt_path = root / 'stage-receipt.json'
                if receipt_path.is_symlink():
                    reason = 'unsafe symlink at Stage receipt: ' + str(receipt_path)
                else:
                    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
            except (OSError, ValueError, TypeError) as error:
                reason = 'missing or invalid Stage receipt: ' + str(error)
            if reason is None and (receipt.get('schema') != BUILT_SCHEMA or
                                   receipt.get('release') != release or
                                   receipt.get('target') != target):
                reason = 'Stage receipt schema/release/target does not match Build'
            if reason is None and receipt.get('build_fingerprint') != info['fingerprint']:
                reason = 'Stage fingerprint does not match latest Build; rerun Stage'
            if reason is None and not isinstance(receipt.get('installed_state'), str):
                reason = 'Stage receipt has no installed file inventory'
            if reason is None:
                # Fast path: no hashing for stable Stage metadata (important for
                # the multi-GiB DevTools closure). Content-check ONLY when
                # metadata drifted, rather than fail on an unrelated ctime.
                try:
                    framework_links = info.get('framework_links', {}) if target == 'mac' else None
                    retired = _retired_stage_files(root, info['files'], receipt, target, release)
                    if retired:
                        reason = 'retired managed Stage file remains: ' + str(retired[0])
                    elif receipt.get('installed_state') != _installed_state(root, info['files'], framework_links=framework_links):
                        reason = _check_stage_files(root, info['files'], target, framework_links=framework_links)
                except (OSError, ValueError, KeyError, RuntimeError) as error:
                    reason = 'Stage file inspection failed: ' + str(error)
        correct = reason is None
        app_present = bool(correct and root is not None and
                           (root / up.APP_ROOTS[target]).is_dir() and
                           not (root / up.APP_ROOTS[target]).is_symlink())
        if correct and not app_present:
            correct = False
            reason = 'staged application root is absent or unsafe'
        states[target] = {'build_present': bool(info), 'build_bytes': info.get('bytes'),
                          'installed_root': str(root) if root else None,
                          'installed_receipt_matches': correct,
                          'installed_app_root_present': app_present,
                          'installed_receipt_error': reason}
    return {'release': release,
            'distribution': str(builds / 'Applications/CinterForgeTerminal/Distribution'),
            'installed_destination': str(steam / 'Applications') if steam else None,
            'targets': states,
            'complete_build_receipt': set(up.APP_TARGETS) <= set(record.get('targets', {})),
            'complete_stage_receipt': set(up.APP_TARGETS) <= set(states) and
                                      all(s['installed_receipt_matches'] for s in states.values())}


def prepare_publish_packages(builds: Path, *, release: str | None = None,
                             notarize: bool = False,
                             reuse_remote_devtools: dict | None = None,
                             targets: tuple[str, ...] | None = None,
                             receipt_name: str = 'four-artifacts.json') -> dict:
    """Only Publish calls this. No Stage and no Setup dependency."""
    up = _up()
    release = release or up.HOST_RELEASE
    builds = _safe_builds(builds)
    selected = targets or up.APP_TARGETS
    record = _load(builds, release, devtools=(selected == ('devtools',)))
    if (not selected or len(set(selected)) != len(selected) or
            not set(selected) <= set(record['targets']) or
            (receipt_name != 'four-artifacts.json' and
             not re.fullmatch(r'(mac|win|linux|devtools)-(artifacts|packages)\.json', receipt_name))):
        raise ValueError('Publish target(s) missing from unpacked Build receipt')
    # Public channels must never silently fall back to an ad-hoc DMG.
    if notarize and 'mac' in selected and not os.environ.get('CINTER_MAC_SIGN_IDENTITY', '').strip():
        raise RuntimeError('Public Mac Publish requires a Developer ID Application signing identity '
                           'with its paired private key; configure BUILDER Keychain before Publish')
    if 'win' in selected:
        from host.windows.msi_installer import preflight_payload
        preflight_payload(record['targets']['win']['files'])
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    try:
        previous = json.loads((root / receipt_name).read_text())
    except (OSError, ValueError, TypeError):
        previous = {}
    # Keep local successful package receipts independently of the final release
    # manifest. A failed later installer must not make earlier verified work dirty.
    checkpoint = root / (receipt_name.removesuffix('.json') + '-checkpoint.json')
    try:
        saved = json.loads(checkpoint.read_text()) if not checkpoint.is_symlink() else {}
    except (OSError, ValueError, TypeError):
        saved = {}
    if not isinstance(saved, dict):
        saved = {}
    if not isinstance(previous, dict) or not isinstance(previous.get('artifacts', {}), dict):
        previous = {}
    cached = (saved.get('artifacts', {}) if saved.get('schema') == 'cinterforge.terminal.package-checkpoint.v1'
              and saved.get('release') == release else {})
    if not isinstance(cached, dict):
        cached = {}
    def remember(target, item):
        cached[target] = item.copy()
        _atomic_json(checkpoint, {'schema': 'cinterforge.terminal.package-checkpoint.v1',
                                  'release': release, 'artifacts': cached})
    artifacts = {}
    for target in selected:
        info = record['targets'][target]
        # Beta and release use the same already-signed Build app. Their
        # manifests and destinations remain separate, not their signatures.
        package_fingerprint = info['fingerprint']
        if target == 'mac':
            # Invalidate legacy drag-to-Applications DMGs.
            from host.mac.mac_dmg import OFFLINE_LAYOUT, offline_recipe_fingerprint
            package_fingerprint = hashlib.sha256((info['fingerprint'] + '|' + offline_recipe_fingerprint()).encode()).hexdigest()
        if target == 'win':
            # Invalidate any earlier MSI-only archive, while retaining the
            # canonical ZIP of the staged Windows product folder.
            package_fingerprint = hashlib.sha256(
                (info['fingerprint'] + '|windows-product-zip-v3-bundled-discovery').encode()).hexdigest()
        name = up.artifact_filename(target)
        old = cached.get(target, previous.get('artifacts', {}).get(target, {}))
        if not isinstance(old, dict):
            old = {}
        path = root / name
        if (old.get('build_fingerprint') == package_fingerprint and
                (target != 'win' or old.get('format') != 'zip-msi') and
                (target != 'mac' or (old.get('format') == 'dmg' and old.get('layout') == OFFLINE_LAYOUT and
                 (not notarize or not os.environ.get('CINTER_MAC_SIGN_IDENTITY', '').strip() or
                  old.get('notarized') is True))) and
                path.is_file() and not path.is_symlink() and
                path.stat().st_size == old.get('bytes') and
                # A matching previously SHA-verified archive can be reused
                # without reading/recompressing a multi-GB SDK on every Publish.
                (target == 'devtools' and old.get('archive_identity') ==
                 up._release_archive_identity(path) or _sha(path) == old.get('sha256'))):
            # A byte-identical cached DMG still needs real split-app acceptance;
            # a previous bundled Stage or signature check cannot certify it.
            if target == 'mac':
                from host.mac.mac_dmg import verify_dmg
                verify_dmg(path, builds, app_name=up.APP_ROOTS['mac'],
                           public=notarize, native_acceptance=True)
            artifacts[target] = old.copy()
            if info.get('build_created_ms'):
                artifacts[target]['build_created_ms'] = info['build_created_ms']
            if target == 'devtools':
                artifacts[target]['archive_identity'] = up._release_archive_identity(path)
            remember(target, artifacts[target])
            print(f'[TERMINAL PUBLISH] {target} clean; reusing verified distribution package', flush=True)
            continue
        if target == 'devtools' and reuse_remote_devtools:
            candidate = reuse_remote_devtools
            if (candidate.get('build_fingerprint') == info['fingerprint'] and
                    candidate.get('target') == 'devtools' and
                    candidate.get('filename') == name and
                    isinstance(candidate.get('sha256'), str) and
                    len(candidate['sha256']) == 64 and
                    isinstance(candidate.get('bytes'), int) and candidate['bytes'] > 0):
                # R2 verified this exact Build content already. No local SDK
                # ZIP is needed on a new BUILDER; only the small release
                # manifest is rebuilt and uploaded after changed applications.
                artifacts[target] = {**candidate, 'remote_only': True}
                print('[TERMINAL PUBLISH] devtools unchanged on R2; '
                      'skipping local ZIP (0 bytes compressed)', flush=True)
                continue
        inputs = {n: _source(builds, n, d, target, verify=True)
                  for n, d in info['files'].items()}
        if target == 'mac':
            # Build supplied a sealed, signed .app; Publish alone builds DMG.
            # Staple a Publish-only copy so Stage never changes signed bytes.
            signed = (builds / 'Applications/CinterForgeTerminal/Prepared/MacSigned/MacSignedRelease' /
                      up.APP_ROOTS['mac'])
            if not signed.is_dir() or signed.is_symlink():
                raise RuntimeError('Signed macOS Build app missing before DMG Publish')
            _check_mac_topology(signed.parent, info.get('framework_links', {}))
            public = notarize and bool(os.environ.get('CINTER_MAC_SIGN_IDENTITY', '').strip())
            from host.mac.mac_dmg import create_offline_dmg
            artifact = create_offline_dmg(signed, path, builds, public=public,
                                  notary_profile=os.environ.get('CINTER_MAC_NOTARY_PROFILE', '').strip())
        else:
            artifact = up._write_release_zip(path, inputs, target=target, release=release,
                                             root=up.APP_ROOTS[target])
        artifact['build_fingerprint'] = package_fingerprint
        if info.get('build_created_ms'):
            artifact['build_created_ms'] = info['build_created_ms']
        if target == 'devtools':
            artifact['archive_identity'] = up._release_archive_identity(path)
        artifacts[target] = artifact
        remember(target, artifact)
    # Publish creates a small MSI referencing the already-verified Windows ZIP.
    # Keep the existing offline download filename and raw ZIP Setup contract.
    installers = {}
    if 'win' in selected:
        from host.windows.msi_installer import publish as publish_msi
        from host.lifecycle.target_publish import package_msi_zip
        win_info = record['targets']['win']
        installer = publish_msi(builds, release=release, entries=win_info['files'], payload=artifacts['win'])
        zip_info = package_msi_zip(builds, installer)
        installers['win-msi'] = {**zip_info, 'msi_bytes': installer['bytes']}
    receipt = {'schema': up.FOUR_SCHEMA, 'release': release, 'artifacts': artifacts,
               'installers': installers,
               'bedrock': 'excluded-until-app-eula-acceptance',
               'native_acceptance': 'separate-target-tests-required'}
    _atomic_json(root / receipt_name, receipt)
    return receipt


def setup_unpack_published(builds: Path, *, release: str | None = None) -> dict:
    """Setup-only: verified published DMG/ZIPs => canonical Builds outputs.

    Never called by Build/Stage/Test. The distribution must already be fetched
    by Setup's network phase; checksums and manifests gate every extracted file.
    """
    up = _up()
    release = release or up.HOST_RELEASE
    builds = _safe_builds(builds)
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    _, report, paths = up._distribution_files(builds, release, verify_installers=False)
    count = {}
    for target in report['artifacts']:
        archive = paths[up.artifact_filename(target)]
        if target == 'mac':
            # Only macOS can mount a DMG; cross-platform Setup restores its
            # own toolchains without pretending it installed a Mac app.
            import sys
            if sys.platform != 'darwin':
                count[target] = 0
                continue
            from host.mac.mac_dmg import restore_dmg
            dest = (builds / 'Applications/CinterForgeTerminal/Applications/mac/arm64/Release' /
                    up.APP_ROOTS['mac'])
            restore_dmg(archive, builds, app_name=up.APP_ROOTS['mac'], destination=dest)
            count[target] = sum(p.is_file() for p in dest.rglob('*'))
            print(f'[TERMINAL SETUP] restored signed mac app from DMG into Builds', flush=True)
            continue
        members = up._verify_release_zip(archive, target=target, release=release)
        files = members['files']
        if target == 'devtools':
            base = builds
            trim = Path('DevTools/Builds')
        elif target == 'mac':
            base = builds / 'Applications/CinterForgeTerminal/Applications/mac/arm64/Release'
            trim = Path('.')
        else:
            base = builds / 'Applications/CinterForgeTerminal/Distribution/Unpacked' / target
            trim = Path('.')
        with __import__('zipfile').ZipFile(archive) as source:
            for name, detail in files.items():
                path = Path(name)
                if target == 'devtools':
                    if path.is_relative_to(trim):
                        base = application_root()
                        rel = path.relative_to(trim)
                        if not rel.parts or rel.parts[0] != 'Toolchains':
                            raise RuntimeError('Unsafe DevTools archive member: ' + name)
                    elif path == Path('DevTools/README.txt'):
                        # Supplemental distribution documentation is not a
                        # toolchain. Preserve it in the Setup-only Builds area.
                        base = builds / 'Applications/CinterForgeTerminal/Prepared/DevTools'
                        rel = Path('README.txt')
                    else:
                        raise RuntimeError('Unexpected DevTools ZIP layout: ' + name)
                else:
                    rel = path
                dest = base / rel
                if dest.is_symlink() or not (dest.resolve().is_relative_to(builds) or
                    (target == 'devtools' and dest.resolve().is_relative_to(application_root() / 'Toolchains'))):
                    raise RuntimeError('Unsafe Setup unpack destination: ' + str(dest))
                if dest.is_file() and dest.stat().st_size == detail['bytes'] and _sha(dest) == detail['sha256']:
                    continue
                dest.parent.mkdir(parents=True, exist_ok=True)
                fd, tmp = tempfile.mkstemp(prefix='Setup-', dir=dest.parent)
                try:
                    digest = hashlib.sha256()
                    with os.fdopen(fd, 'wb') as out, source.open(name) as inp:
                        for block in iter(lambda: inp.read(4*1024*1024), b''):
                            digest.update(block)
                            out.write(block)
                    if digest.hexdigest() != detail['sha256']:
                        raise RuntimeError('Setup unpack checksum mismatch: ' + name)
                    Path(tmp).chmod(detail['mode'])
                    os.replace(tmp, dest)
                finally:
                    Path(tmp).unlink(missing_ok=True)
        count[target] = len(files)
        print(f'[TERMINAL SETUP] restored {target}: {len(files)} files into Builds', flush=True)
    return {'release': release, 'restored_files': count}


def _require_devtools(builds: Path) -> None:
    """Read-only prerequisite check; never build or download an SDK here."""
    from host.windows.windows_environment import WindowsCrossEnvironment
    from host.lifecycle.webview import provision, provision_webview2
    from host.windows.windows_fixed_runtime import verify as verify_fixed
    from host.lagomorph.lagomorph_setup import HFS_DEB_NAME, HFS_DEB_SHA256
    required = (
        'Toolchains/mac/env/bin/colima', 'Toolchains/mac/env/bin/docker',
        'Toolchains/mac/env/bin/docker-buildx', 'Toolchains/mac/env/bin/python3',
        'Toolchains/mac/env/bin/cmake', 'Toolchains/mac/env/bin/ninja',
        'Toolchains/mac/env/bin/node', 'Toolchains/mac/env/bin/npm',
        'Toolchains/mac/env/bin/npx', 'Toolchains/mac/env/bin/skopeo',
        'Toolchains/mac/env/bin/wixl', 'Toolchains/mac/lima/bin/limactl',
        'Toolchains/mac/qemu/bin/qemu-system-x86_64',
        'Toolchains/mac/linuxkit/bin/linuxkit',
        'Toolchains/Windows/MSYS2/usr/bin/bash.exe',
        'Toolchains/Retro68/retro68-image.json', 'Toolchains/Retro68/retro68-amd64.tar',
    )
    for rel in required:
        path = application_root() / rel
        if not path.is_file() or not path.resolve().is_relative_to(application_root() / 'Toolchains'):
            raise RuntimeError('DevTools prerequisite missing: ' + str(path))
    from webapp.runtime.CinterForgeNodeTools import packaged_launchers
    packaged_launchers(application_root() / 'Toolchains/mac/env')
    from host.devtools.devtooling import RETRO68_SCHEMA, RETRO68_IMAGE, RETRO68_SOURCE
    retro = application_root() / 'Toolchains/Retro68'
    receipt = retro / 'retro68-image.json'
    archive = retro / 'retro68-amd64.tar'
    data = json.loads(receipt.read_text(encoding='utf-8'))
    if (receipt.is_symlink() or archive.is_symlink() or
            data.get('schema') != RETRO68_SCHEMA or data.get('image') != RETRO68_IMAGE or
            data.get('source') != RETRO68_SOURCE or data.get('platform') != 'linux/amd64' or
            not re.fullmatch(r'sha256:[0-9a-f]{64}', data.get('registry_digest', '')) or
            data.get('archive_bytes') != archive.stat().st_size or
            data.get('archive_sha256') != _sha(archive)):
        raise RuntimeError('DevTools Retro68 archive/receipt failed verification')
    from host.lifecycle.assets_dependency import media_toolchains_ready
    if not media_toolchains_ready(builds):
        raise RuntimeError('DevTools media or cross-toolchain closure missing')
    folder, chosen = WindowsCrossEnvironment.validate_staged(builds)
    selector = folder / 'active-image.json'
    if not selector.is_file() or selector.is_symlink():
        raise RuntimeError('Missing active DevTools OCI image selector')
    active = json.loads(selector.read_text(encoding='utf-8'))
    if any(active.get(key) != chosen.get(key) for key in
           ('dockerfile_sha256', 'image', 'archive_sha256', 'wine_version')):
        raise RuntimeError('Active DevTools OCI image differs from verified recipe')
    provision(builds)
    provision_webview2(builds)
    verify_fixed(builds)
    package = application_root() / 'Toolchains/Linux/hfsutils/3.2.6-15' / HFS_DEB_NAME
    if not package.is_file() or _sha(package) != HFS_DEB_SHA256:
        raise RuntimeError('DevTools HFS assembly package missing or modified')


def setup_restore_if_needed(builds: Path, *, release: str | None = None,
                            distribution_url: str | None = None) -> dict:
    """Setup consumes only the independently published SDK; never builds it.

    Existing compatible shared tools take precedence. Default to the beta SDK
    on the developer build host; installed retail apps use their public channel.
    """
    import sys
    builds = _safe_builds(builds)
    try:
        _require_devtools(builds)
    except (OSError, RuntimeError, ValueError, KeyError) as error:
        print('[DEVTOOLS] local prerequisites incomplete: ' + str(error), flush=True)
    else:
        print('[DEVTOOLS] reusing existing shared Toolchains', flush=True)
        return {'source': 'existing-provisioned-Builds', 'downloaded': False}
    url = distribution_url or os.environ.get('CINTER_DEVTOOLS_DISTRIBUTION',
        'https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta')
    from urllib.parse import urlsplit
    parsed = urlsplit(url)
    if (parsed.scheme, parsed.netloc) != ('https', 'cinterforge.ucreg.io') or parsed.path not in (
            '/CinterForgeTerminal/Distribution', '/CinterForgeTerminal/Distribution/beta'):
        raise RuntimeError('DevTools Setup requires the approved public Distribution or beta channel')
    webapp = str(Path(__file__).resolve().parents[2] / 'webapp')
    sys.path.insert(0, webapp)
    try:
        from runtime.CinterForgeDevTools import _install_devtools_components
        _install_devtools_components(builds, distribution=url, confirm=False)
        _require_devtools(builds)
    finally:
        sys.path.remove(webapp)
    return {'source': url, 'downloaded': True, 'release': release or _up().HOST_RELEASE}


def devtools_stage(builds: Path, *, tested: bool = False) -> dict:
    """Stage the SDK in its existing shared Toolchains; seal its inventory.

    Test uses the same inventory, after real tool execution. No Steam copy.
    """
    builds = _safe_builds(builds)
    release = _up().HOST_RELEASE
    info = _load(builds, release, devtools=True)['targets']['devtools']
    for name, detail in info['files'].items():
        _source(builds, name, detail, 'devtools', verify=True)
    root = builds / 'Applications/CinterForgeTerminal/DevTools' / release
    record = {'schema': BUILT_SCHEMA, 'release': release, 'target': 'devtools',
              'build_fingerprint': info['fingerprint']}
    stage = root / 'build-stage.json'
    if tested:
        if not stage.is_file() or stage.is_symlink() or json.loads(stage.read_text()) != record:
            raise RuntimeError('DevTools must be staged before Test')
        _atomic_json(root / 'build-test.json', record)
    else:
        _atomic_json(stage, record)
        (root / 'build-test.json').unlink(missing_ok=True)
    return record


def require_devtools_test(builds: Path, *, stage_only: bool = False) -> None:
    release = _up().HOST_RELEASE
    info = _load(builds, release, devtools=True)['targets']['devtools']
    root = builds / 'Applications/CinterForgeTerminal/DevTools' / release
    expected = {'schema': BUILT_SCHEMA, 'release': release, 'target': 'devtools',
                'build_fingerprint': info['fingerprint']}
    for name, detail in info['files'].items():
        _source(builds, name, detail, 'devtools', verify=True)
    for filename in (('build-stage.json',) if stage_only else ('build-stage.json', 'build-test.json')):
        path = root / filename
        if (not path.is_file() or path.is_symlink() or
                json.loads(path.read_text()) != expected):
            raise RuntimeError('DevTools must pass its own Stage and Test before Publish')
    if stage_only:
        (root / 'build-test.json').unlink(missing_ok=True)


# Compatibility for callers predating the Mac DMG distribution format.
prepare_publish_zips = prepare_publish_packages

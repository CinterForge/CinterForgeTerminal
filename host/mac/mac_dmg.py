"""Reusable direct-distribution macOS drag-to-Applications DMG packaging.

Publish owns DMG creation and notarization. Setup owns verified extraction.
Neither Build, Stage nor Test calls this module. The OS/keychain own signing
credentials; never copy profiles or private keys into a release image.
"""
# CINTERFORGE SOURCE HEADER — host/mac/mac_dmg.py
# PURPOSE: Implements the macOS mac dmg adapter, packaging, signing or bootstrap boundary used by the native Terminal lifecycle.
# OWNERSHIP: This authored source is part of one canonical Terminal runtime.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# KEY CLASSES / METHODS:
#   _require_mac: Handle require mac through this component's established interfaces.
#   _run: Run run for this module.
#   _sha: Handle sha through this component's established interfaces.
#   _validate_app: Validate validate app for this module.
#   mounted_dmg: Mount only inside Builds, always detach; do not touch global /Volumes.
#   verify_dmg: Verify actual mounted contents; for public DMGs also verify Apple ticket.
#   _notarize_dmg: Handle notarize dmg through this component's established interfaces.
#   create_dmg: Create app + Applications shortcut + README, optionally notarize DMG.
#   restore_dmg: Setup-only: safely restore an app from an already SHA-verified DMG.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
from __future__ import annotations

from contextlib import contextmanager
import hashlib
import json
import os
import plistlib
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

from host.lifecycle.server_sdk import import_member


# The authored installer README is shared by the Mac DMG and Windows MSI.
# Do not regenerate or embed a stale alternate copy in the Python producer.
INSTALLER_ASSETS = Path(__file__).resolve().parents[2] / 'app/build/resources/installer'
INSTALL_README_PATH = INSTALLER_ASSETS / 'README.md'
DMG_BACKGROUND_PATH = INSTALLER_ASSETS / 'DMGBackground.png'
DMG_LAYOUT_SCRIPT_PATH = INSTALLER_ASSETS / 'mac_dmg.applescript'
INSTALL_README = INSTALL_README_PATH.read_text(encoding='utf-8')
OFFLINE_INSTALLER = 'Install CinterForge Terminal.pkg'
OFFLINE_LAYOUT = 'native-catalog-pkg-v2'
OFFLINE_SCRIPT = INSTALLER_ASSETS / 'mac_catalog_preinstall.sh'



def _require_mac() -> None:
    if sys.platform != 'darwin':
        raise RuntimeError('DMG creation or extraction requires macOS and hdiutil')


def _run(args: list[str]) -> None:
    subprocess.run(args, check=True, timeout=1800)


def _sha(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as source:
        for block in iter(lambda: source.read(4 * 1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def _validate_app(app: Path) -> None:
    if not app.is_dir() or app.is_symlink() or app.suffix != '.app':
        raise RuntimeError('DMG input must be a real signed macOS .app directory')
    if not (app / 'Contents/Info.plist').is_file() or not (app / 'Contents/MacOS').is_dir():
        raise RuntimeError('DMG application bundle is incomplete: ' + str(app))
    with (app / 'Contents/Info.plist').open('rb') as plist_file:
        info = plistlib.load(plist_file)
    icon_name = str(info.get('CFBundleIconFile') or 'AppIcon.icns')
    if '/' in icon_name or '\\' in icon_name or icon_name in ('.', '..'):
        raise RuntimeError('Invalid macOS bundle icon path')
    if not icon_name.endswith('.icns'):
        icon_name += '.icns'
    if not (app / 'Contents/Resources' / icon_name).is_file():
        raise RuntimeError('Mac application is missing its declared product icon: ' + str(app))
    for item in app.rglob('*'):
        if item.is_symlink():
            # Legitimate bundle symlinks are relative and resolve inside the app.
            link = os.readlink(item)
            if os.path.isabs(link) or not (item.parent / link).resolve().is_relative_to(app.resolve()):
                raise RuntimeError('Unsafe application bundle symlink: ' + str(item))
    # Product-neutral Developer ID/ad-hoc signature validation. CinterForge
    # Terminal also uses its native Host signing check in the Build phase.
    _run(['/usr/bin/codesign', '--verify', '--deep', '--strict', '--verbose=2', str(app)])


@contextmanager
def mounted_dmg(dmg: Path, builds: Path):
    """Mount only inside Builds, always detach; do not touch global /Volumes."""
    _require_mac()
    if not dmg.is_file() or dmg.is_symlink():
        raise FileNotFoundError('Missing or unsafe macOS DMG: ' + str(dmg))
    scratch = builds / 'Intermediates/CinterForgeTerminal/DMG'
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='Mount-', dir=scratch) as directory:
        mount = Path(directory) / 'Volume'
        mount.mkdir()
        attached = False
        try:
            _run(['/usr/bin/hdiutil', 'attach', '-readonly', '-nobrowse', '-noautoopen',
                  '-mountpoint', str(mount), str(dmg)])
            attached = True
            yield mount
        finally:
            if attached:
                _run(['/usr/bin/hdiutil', 'detach', str(mount)])


def verify_dmg(dmg: Path, builds: Path, *, app_name: str, public: bool = False,
               expected_readme: bytes | None = None,
               expected_background: bytes | None = None,
               native_acceptance: bool = False) -> None:
    """Verify actual mounted contents; optionally run the split installer payload."""
    _require_mac()
    _run(['/usr/bin/hdiutil', 'verify', str(dmg)])
    with mounted_dmg(dmg, builds) as volume:
        if (volume / OFFLINE_INSTALLER).exists() or (volume / OFFLINE_INSTALLER).is_symlink():
            if expected_readme is not None and (volume / 'README.md').read_bytes() != expected_readme:
                raise RuntimeError('Compressed offline DMG has an altered README')
            with offline_payload(volume, builds, app_name=app_name, public=public) as (app, raw):
                if native_acceptance:
                    _accept_offline_payload(volume, builds, app, raw)
            return  # Apple's data-carrier layout does not staple the outer DMG.
        if native_acceptance:
            raise RuntimeError('Native release acceptance requires the current offline installer layout')
        app = volume / app_name
        _validate_app(app)
        shortcut = volume / 'Applications'
        if not shortcut.is_symlink() or os.readlink(shortcut) != '/Applications':
            raise RuntimeError('DMG missing the drag-to-Applications shortcut')
        readme = volume / 'README.md'
        if not readme.is_file() or readme.is_symlink():
            raise RuntimeError('DMG missing its installation README')
        visible = {p.name for p in volume.iterdir() if not p.name.startswith('.')}
        if visible != {app_name, 'Applications', 'README.md'}:
            raise RuntimeError('DMG contains unexpected visible top-level payloads')
        if expected_readme is not None and readme.read_bytes() != expected_readme:
            raise RuntimeError('Compressed DMG contains a stale or altered installer README')
        if expected_background is not None:
            background = volume / '.background/DMGBackground.png'
            if not background.is_file() or background.read_bytes() != expected_background:
                raise RuntimeError('Compressed DMG missing the authored background')
            finder_layout = volume / '.DS_Store'
            if not finder_layout.is_file() or finder_layout.stat().st_size == 0:
                raise RuntimeError('Compressed DMG is missing its Finder icon layout')
        if public:
            _run(['xcrun', 'stapler', 'validate', str(app)])
            _run(['/usr/sbin/spctl', '--assess', '--type', 'execute', '--verbose=4', str(app)])
    if public:
        _run(['xcrun', 'stapler', 'validate', str(dmg)])


def _notarize_container(dmg: Path, profile: str) -> None:
    import json
    if not profile:
        raise RuntimeError('Public macOS distribution requires the notarytool keychain profile')
    from host.mac.xcode_signing import login_keychain_environment
    result = subprocess.run(['xcrun', 'notarytool', 'submit', str(dmg),
                             '--keychain-profile', profile, '--wait',
                             '--output-format', 'json'],
                            capture_output=True, text=True, timeout=3600,
                            env=login_keychain_environment())
    try:
        response = json.loads(result.stdout)
    except (ValueError, TypeError):
        response = {}
    if result.returncode or response.get('status') != 'Accepted':
        raise RuntimeError('Mac notarization rejected: ' + (result.stderr or result.stdout)[-5000:])
    _run(['xcrun', 'stapler', 'staple', str(dmg)])


def _style_editable_dmg(editable: Path, root: Path, *,
                        volume_name: str, app_name: str,
                        expected_readme: bytes, expected_background: bytes) -> None:
    """Use Finder's own .DS_Store format; no new build dependency or VM."""
    mount = root / 'EditableMount'
    mount.mkdir()
    # The Finder layout is authored and reviewed as an installer resource.
    # Publish executes that file directly; it must not generate AppleScript.
    script = DMG_LAYOUT_SCRIPT_PATH
    if not script.is_file() or script.is_symlink():
        raise RuntimeError('DMG Publish requires checked-in installer/mac_dmg.applescript')
    attached = False
    try:
        # Unlike verification mounts, Publish's writable layout mount must be
        # visible in Finder: the user can watch the authored layout being applied.
        # Keep the mount in Builds and avoid an implicit extra Finder window;
        # the checked-in AppleScript opens the exact mounted path explicitly.
        print(f'[MAC DMG] Attaching writable Finder-visible volume: {mount}', flush=True)
        _run(['/usr/bin/hdiutil', 'attach', '-noautoopen',
              '-mountpoint', str(mount), str(editable)])
        attached = True
        if not (mount / app_name).is_dir() or not (mount / 'Applications').is_symlink():
            raise RuntimeError('Writable DMG was not mounted with the expected app and Applications shortcut')
        print('[MAC DMG] Finder will display and arrange the app, Applications, and README', flush=True)
        _run(['/usr/bin/osascript', str(script), volume_name, app_name, str(mount)])
        # A successful AppleScript exit alone does not prove that Finder saved
        # the presentation. Do not silently publish an unstyled image.
        metadata = mount / '.DS_Store'
        if not metadata.is_file() or metadata.stat().st_size == 0:
            raise RuntimeError('Finder did not write the DMG icon-view .DS_Store')
        background = mount / '.background/DMGBackground.png'
        readme = mount / 'README.md'
        if not background.is_file() or background.read_bytes() != expected_background:
            raise RuntimeError('DMG background differs from authored installer artwork')
        if not readme.is_file() or readme.read_bytes() != expected_readme:
            raise RuntimeError('DMG README differs from authored installer README.md')
    finally:
        if attached:
            _run(['/usr/bin/hdiutil', 'detach', str(mount)])


def create_dmg(app: Path, output: Path, builds: Path, *,
               volume_name: str, readme: str | None = None,
               public: bool = False, notary_profile: str = '') -> dict:
    """Publish-only: build a styled, verified, optionally notarized DMG."""
    _require_mac()
    _validate_app(app)
    if not output.is_relative_to(builds) or output.suffix.lower() != '.dmg':
        raise RuntimeError('Publish DMG must be generated under canonical Builds')
    if (not INSTALL_README_PATH.is_file() or INSTALL_README_PATH.is_symlink()
            or not DMG_BACKGROUND_PATH.is_file() or DMG_BACKGROUND_PATH.is_symlink()
            or not DMG_LAYOUT_SCRIPT_PATH.is_file() or DMG_LAYOUT_SCRIPT_PATH.is_symlink()):
        raise RuntimeError('DMG Publish requires installer/README.md, '
                           'installer/DMGBackground.png and installer/mac_dmg.applescript')
    # Use the real README from disk, not an inline generated template. Keep the
    # existing explicit readme override for callers that use it.
    readme_bytes = (INSTALL_README_PATH.read_bytes() if readme is None else
                    readme.encode('utf-8'))
    background_bytes = DMG_BACKGROUND_PATH.read_bytes()
    if not background_bytes.startswith(b'\x89PNG\r\n\x1a\n'):
        raise RuntimeError('Installer DMGBackground.png is not a PNG image')
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch = builds / 'Intermediates/CinterForgeTerminal/DMG'
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='Publish-', dir=scratch) as directory:
        root = Path(directory)
        content = root / 'Content'
        content.mkdir()
        shutil.copytree(app, content / app.name, symlinks=True)
        (content / 'Applications').symlink_to('/Applications', target_is_directory=True)
        (content / 'README.md').write_bytes(readme_bytes)
        background_dir = content / '.background'
        background_dir.mkdir()
        (background_dir / 'DMGBackground.png').write_bytes(background_bytes)

        editable = root / 'Editable.dmg'
        candidate = root / 'Package.dmg'
        print('[MAC DMG] Creating writable HFS+ layout source', flush=True)
        _run(['/usr/bin/hdiutil', 'create', '-ov', '-format', 'UDRW', '-fs', 'HFS+',
              '-volname', volume_name, '-srcfolder', str(content), str(editable)])
        _style_editable_dmg(editable, root, volume_name=volume_name,
                            app_name=app.name, expected_readme=readme_bytes,
                            expected_background=background_bytes)
        print('[MAC DMG] Compressing Finder-customized image', flush=True)
        _run(['/usr/bin/hdiutil', 'convert', str(editable), '-format', 'UDZO',
              '-o', str(candidate)])
        if public:
            _notarize_container(candidate, notary_profile)
        verify_dmg(candidate, builds, app_name=app.name, public=public,
                   expected_readme=readme_bytes, expected_background=background_bytes)
        # Only promote an independently verified complete image.
        candidate.replace(output)
    return {'filename': output.name, 'sha256': _sha(output),
            'bytes': output.stat().st_size, 'target': 'mac', 'format': 'dmg',
            'app_name': app.name, 'notarized': bool(public)}


def restore_dmg(dmg: Path, builds: Path, *, app_name: str, destination: Path) -> None:
    """Setup-only: safely restore an app from an already SHA-verified DMG."""
    _require_mac()
    if not destination.is_relative_to(builds) or destination.name != app_name:
        raise RuntimeError('Unsafe Setup DMG destination')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise RuntimeError('Unsafe existing Mac application symlink')
    with mounted_dmg(dmg, builds) as volume:
        if (volume / OFFLINE_INSTALLER).exists() or (volume / OFFLINE_INSTALLER).is_symlink():
            from webapp.runtime.CinterForgePaths import application_root
            from webapp.runtime.CinterForgeOfflineCatalog import install_local
            with offline_payload(volume, builds, app_name=app_name) as (source, raw):
                install_local(volume / 'Catalog', raw, application_root(create=True))
                _restore_app(source, destination)
        else:
            _restore_app(volume / app_name, destination)


def _restore_app(source: Path, destination: Path) -> None:
    _validate_app(source)
    app_name = destination.name
    incoming = destination.parent / (app_name + '.setup-incoming')
    backup = destination.parent / (app_name + '.setup-previous')
    # An interrupted older Setup must not leave the app missing or
    # permanently block all future retries. Recover an owned backup, then
    # discard only our own incomplete incoming candidate.
    if backup.is_symlink() or incoming.is_symlink():
        raise RuntimeError('Unsafe Setup application recovery symlink')
    if backup.is_dir():
        if destination.exists():
            raise RuntimeError('Conflicting Setup Mac application backup')
        backup.replace(destination)
    if incoming.is_dir():
        shutil.rmtree(incoming)
    try:
        shutil.copytree(source, incoming, symlinks=True)
        _validate_app(incoming)
        previous = destination.exists()
        if previous:
            if not destination.is_dir():
                raise RuntimeError('Existing Setup Mac app is not a bundle directory')
            destination.replace(backup)
        try:
            incoming.replace(destination)
        except BaseException:
            if previous and backup.exists():
                backup.replace(destination)
            raise
        if previous:
            shutil.rmtree(backup)
    finally:
        if incoming.exists() and not incoming.is_symlink():
            shutil.rmtree(incoming)


def offline_recipe_fingerprint() -> str:
    """Invalidate cached distribution if installer source changes independently of Build."""
    digest = hashlib.sha256(OFFLINE_LAYOUT.encode())
    for path in (Path(__file__), OFFLINE_SCRIPT, INSTALL_README_PATH):
        digest.update(_sha(path).encode())
    return digest.hexdigest()


def _application_team(app: Path) -> str:
    import re
    authority = subprocess.run(['/usr/bin/codesign', '-dv', '--verbose=4', str(app)],
                               capture_output=True, text=True, check=True)
    detail = authority.stderr + authority.stdout
    match = re.search(r'^TeamIdentifier=([A-Z0-9]{10})$', detail, re.MULTILINE)
    if 'Authority=Developer ID Application:' not in detail or not match:
        raise RuntimeError('Offline public installer requires Developer ID Application signature')
    return match.group(1)


def _verify_installer(pkg: Path, team: str) -> None:
    from host.mac.xcode_signing import login_keychain_environment
    result = subprocess.run(['/usr/sbin/pkgutil', '--check-signature', str(pkg)],
                            capture_output=True, text=True, check=True,
                            env=login_keychain_environment())
    if not any('Developer ID Installer:' in line and line.rstrip().endswith(f'({team})')
               for line in (result.stdout + result.stderr).splitlines()):
        raise RuntimeError('Offline installer does not have a matching Developer ID Installer signature')
    _run(['xcrun', 'stapler', 'validate', str(pkg)])
    _run(['/usr/sbin/spctl', '--assess', '--type', 'install', '--verbose=4', str(pkg)])


@contextmanager
def offline_payload(volume: Path, builds: Path, *, app_name: str, public: bool = False):
    """Inspect actual flat package payload and its signed Catalog binding."""
    from webapp.runtime import CinterForgeOfflineCatalog as catalog
    visible = {p.name for p in volume.iterdir() if not p.name.startswith('.')}
    if visible != {OFFLINE_INSTALLER, 'Catalog', 'README.md'}:
        raise RuntimeError('Unexpected offline DMG layout: ' + str(sorted(visible)))
    pkg, readme = volume / OFFLINE_INSTALLER, volume / 'README.md'
    if any(not p.is_file() or p.is_symlink() for p in (pkg, readme)):
        raise RuntimeError('Offline DMG installer or README is missing or redirected')
    scratch = builds / 'Intermediates/CinterForgeTerminal/DMG'
    scratch.mkdir(parents=True, exist_ok=True)
    with import_member('Common.Hosting.filesystem').generated_scratch(
            prefix='Inspect-', dir=scratch) as directory:
        expanded = Path(directory) / 'Package'
        _run(['/usr/sbin/pkgutil', '--expand-full', str(pkg), str(expanded)])
        app = expanded / 'Payload/Applications' / app_name
        _validate_app(app)
        service = app / catalog.APP_RELATIVE
        pointer = service / catalog.MANIFEST
        if (not pointer.is_file() or pointer.is_symlink() or
                (service / 'Catalog').exists() or (service / 'Catalog').is_symlink()):
            raise RuntimeError('Installer app missing sealed Catalog manifest or contains duplicate Catalog')
        raw = pointer.read_bytes()
        expected = catalog.records(raw)
        catalog.verify(volume / 'Catalog', raw)
        # pkgutil --expand-full also expands the signed script archive. Bind
        # the preinstall checksums to the exact manifest in the sealed app.
        scripts = expanded / 'Scripts'
        if ((scripts / 'catalog-id').read_text().strip() != catalog.identity(raw) or
                (scripts / 'catalog-files').read_text() != _catalog_checksum_list(expected)):
            raise RuntimeError('Installer scripts and signed app Catalog inventory disagree')
        if (not (scripts / 'preinstall').is_file() or
                (scripts / 'preinstall').read_bytes() != OFFLINE_SCRIPT.read_bytes()):
            raise RuntimeError('Offline Installer missing the current native Catalog install script')
        if public:
            _verify_installer(pkg, _application_team(app))
        yield app, raw


def _accept_offline_payload(volume: Path, builds: Path, app: Path, raw: bytes) -> None:
    """Run the actual signed split app using the existing privilege-free Setup installation.

    This is native application acceptance of the exact installer payload, not
    an execution of the privileged macOS Installer. Retail installation remains
    a separate end-user acceptance check.
    """
    from host.mac.mac_app import accept_native_ui, require_native_ui_port_free
    from webapp.runtime.CinterForgePaths import application_root
    from webapp.runtime.CinterForgeOfflineCatalog import install_local
    require_native_ui_port_free()
    root = application_root(create=True) / 'Intermediates/CinterForgeTerminal/ReleaseAcceptance'
    root.mkdir(parents=True, exist_ok=True)
    if root.is_symlink() or not root.resolve().is_relative_to(application_root()):
        raise RuntimeError(f'Unsafe native release acceptance root: {root}')
    with import_member('Common.Hosting.filesystem').generated_scratch(
            prefix='User-', dir=root) as directory:
        user_root = Path(directory)
        install_local(volume / 'Catalog', raw, user_root)
        print('[MAC RELEASE] Running actual split installer application with isolated native data', flush=True)
        accept_native_ui(builds, launcher=app / 'Contents/MacOS/CinterForgeTerminal',
                         install_root=user_root)


def _catalog_checksum_list(records: dict) -> str:
    return ''.join(f'{row["sha256"]}|{name}\n' for name, row in sorted(records.items()))


def _seal_offline_app(app: Path, *, public: bool) -> None:
    """Only re-seal the outer application after moving non-native Card data.

    Nested code, VM entitlements, framework signatures and signed receipts are
    left byte-for-byte intact. Never use --deep for signing.
    """
    from host.mac.mac_app import _codesign
    from host.mac.xcode_signing import login_keychain_environment
    identity = os.environ.get('CINTER_MAC_SIGN_IDENTITY', '').strip()
    if public and not identity:
        raise RuntimeError('Offline public application has no Developer ID signing identity')
    flags = ['--options', 'runtime', '--timestamp'] if identity else ['--timestamp=none']
    previous_home = os.environ.get('HOME')
    try:
        os.environ['HOME'] = login_keychain_environment()['HOME']
        _codesign(['--force', '--preserve-metadata=entitlements', '--sign', identity or '-',
                   *flags, str(app)])
    finally:
        if previous_home is None:
            os.environ.pop('HOME', None)
        else:
            os.environ['HOME'] = previous_home
    _validate_app(app)


def create_offline_dmg(app: Path, output: Path, builds: Path, *,
                       public: bool = False, notary_profile: str = '') -> dict:
    """One offline installer DMG, notarize the executable package only.

    The original Build app is never modified. macOS Installer consumes a signed
    component pkg, and a read-only Catalog data folder is carried beside it for installation into the native user root.
    This follows Apple's large-upload exception for non-executable data.
    """
    from webapp.runtime import CinterForgeOfflineCatalog as catalog
    from host.mac.xcode_signing import installer_signing_identity, run_installer_pkgbuild
    _require_mac()
    _validate_app(app)
    if not output.is_relative_to(builds) or output.suffix.lower() != '.dmg':
        raise RuntimeError('Offline DMG must be generated under canonical Builds')
    installer_identity = installer_signing_identity(_application_team(app)) if public else ''
    if public and not notary_profile:
        raise RuntimeError('Offline public Installer requires notarytool Keychain profile')
    if not OFFLINE_SCRIPT.is_file() or OFFLINE_SCRIPT.is_symlink():
        raise RuntimeError('Missing authored offline Catalog installer script')
    original_catalog = app / catalog.APP_RELATIVE / 'Catalog'
    raw = catalog.inventory(original_catalog)
    expected = catalog.records(raw)
    data_bytes = sum(row['bytes'] for row in expected.values())
    # Refuse to publish against an app built before this runtime path existed.
    if not any(app.glob('Contents/Resources/Builds/Python/Host/mac/arm64/*/webapp/runtime/CinterForgeOfflineCatalog.py')):
        raise RuntimeError('Build Mac with the current offline Catalog runtime before Publish')
    output.parent.mkdir(parents=True, exist_ok=True)
    scratch = builds / 'Intermediates/CinterForgeTerminal/DMG'
    scratch.mkdir(parents=True, exist_ok=True)
    with import_member('Common.Hosting.filesystem').generated_scratch(
            prefix='OfflinePublish-', dir=scratch) as directory:
        root = Path(directory)
        content = root / 'Content'
        payload = root / 'Payload'
        scripts = root / 'Scripts'
        content.mkdir()
        scripts.mkdir()
        (payload / 'Applications').mkdir(parents=True)
        copy = payload / 'Applications' / app.name
        _run(['/usr/bin/ditto', str(app), str(copy)])
        service = copy / catalog.APP_RELATIVE
        if (service / catalog.MANIFEST).exists():
            raise RuntimeError('Build unexpectedly already contains split Catalog')
        (service / 'Catalog').rename(content / 'Catalog')
        catalog.verify(content / 'Catalog', raw)
        (service / catalog.MANIFEST).write_bytes(raw)
        _seal_offline_app(copy, public=public)
        shutil.copyfile(OFFLINE_SCRIPT, scripts / 'preinstall')
        (scripts / 'preinstall').chmod(0o755)
        (scripts / 'catalog-id').write_text(catalog.identity(raw) + '\n')
        (scripts / 'catalog-files').write_text(_catalog_checksum_list(expected))
        with (copy / 'Contents/Info.plist').open('rb') as stream:
            version = plistlib.load(stream)['CFBundleVersion']
        components = root / 'Components.plist'
        with components.open('wb') as stream:
            plistlib.dump([{'RootRelativeBundlePath': 'Applications/' + app.name,
                            'BundleIsRelocatable': False, 'BundleIsVersionChecked': False,
                            'BundleHasStrictIdentifier': True, 'BundleOverwriteAction': 'upgrade'}], stream)
        pkg = content / OFFLINE_INSTALLER
        command = ['/usr/bin/pkgbuild', '--root', str(payload), '--component-plist', str(components),
                   '--scripts', str(scripts), '--install-location', '/', '--identifier',
                   'com.cinterforge.terminal.offline', '--version', str(version)]
        if public:
            command.extend(['--sign', installer_identity, '--timestamp'])
        command.append(str(pkg))
        run_installer_pkgbuild(command, timeout=1800)
        (content / 'README.md').write_bytes(INSTALL_README_PATH.read_bytes())
        # Prove the pkgbuild payload and the signed data binding before upload.
        with offline_payload(content, builds, app_name=app.name):
            pass
        installer_bytes = pkg.stat().st_size
        print(f'[MAC NOTARY] Installer {installer_bytes:,} bytes; excluded Catalog {data_bytes:,} bytes '
              f'({len(expected)} files); final DMG is not uploaded to Apple', flush=True)
        if public:
            _notarize_container(pkg, notary_profile)
            _verify_installer(pkg, _application_team(copy))
        # This package, not a drag-to-Applications app, is the single user action.
        candidate = root / 'Package.dmg'
        _run(['/usr/bin/hdiutil', 'create', '-ov', '-format', 'UDZO', '-fs', 'HFS+',
              '-volname', 'CinterForge Terminal', '-srcfolder', str(content), str(candidate)])
        verify_dmg(candidate, builds, app_name=app.name, public=public,
                   expected_readme=(content / 'README.md').read_bytes(), native_acceptance=True)
        candidate.replace(output)
    return {'filename': output.name, 'sha256': _sha(output), 'bytes': output.stat().st_size,
            'target': 'mac', 'format': 'dmg', 'layout': OFFLINE_LAYOUT,
            'app_name': app.name, 'notarized': bool(public), 'dmg_notarized': False,
            'notarization_scope': 'installer-pkg', 'installer_bytes': installer_bytes,
            'notary_upload_bytes': installer_bytes if public else 0,
            'catalog_bytes_excluded': data_bytes, 'catalog_sha256': catalog.identity(raw)}

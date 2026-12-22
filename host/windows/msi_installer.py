"""Native Debian wixl Windows Installer producer for the existing CinterForge lifecycle.

Setup checks pinned compiler dependencies without executing tests.
Test compiles, inspects and extracts a real x64 MSI using staged tools. Publish
uses a small wixl seed, msibuild table import and verified external cabinets.
No WiX 3 executable, PE32 loader, Wine Mono, provisioning, or extraction is
needed by MSI packaging. Other Windows guest testing still uses patched Wine.
"""
# CINTERFORGE SOURCE HEADER — host/windows/msi_installer.py
# PURPOSE: Packages and verifies a real Windows MSI and its installation/uninstall registration tables.
# OWNERSHIP: This authored source is part of one canonical Terminal runtime.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# KEY CLASSES / METHODS:
#   _builds: Handle builds through this component's established interfaces.
#   _stage: Stage stage for this module.
#   _sha: Handle sha through this component's established interfaces.
#   _check_tools: Publish requires Test's real compiler acceptance, never installs tools.
#   _cross: Handle cross through this component's established interfaces.
#   _MacNativeMSITools: class responsible for  macnativemsitools
#   _MacNativeMSITools.path: Handle path through this component's established interfaces.
#   _MacNativeMSITools.execute: Execute execute for this module.
#   _native_receipt: Handle native receipt through this component's established interfaces.
#   _native_compiler: Publish must not install tools; select only Setup-accepted macOS arm64.
#   ...and 21 additional internal entry points; see their local documentation.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
from __future__ import annotations

from webapp.runtime.CinterForgePaths import application_root

import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path
import re
import shutil
import struct
from collections import Counter
import uuid
import xml.etree.ElementTree as ET

from host.lifecycle.setup_progress import progress_step

WIXL_PACKAGE_VERSION = '0.106+repack-1'  # Debian Trixie package provided by msitools source

UPGRADE_CODE = '506BDCC3-BB2B-5035-BC0D-FD99F49F3CB3'
GUID_NAMESPACE = uuid.UUID('e67096da-e7c1-4c25-9a96-68b6eea50ff1')
NS = 'http://schemas.microsoft.com/wix/2006/wi'
SCHEMA = 'cinterforge.terminal.windows-msi-preflight.v9'
# Increment when authored MSI structure or compiler invocation changes.
PUBLISH_RECIPE = 'cinterforge.terminal.windows-msi-publish.v9-checksummed-offline-table-media'

from host.windows.msi_cabinets import (FEATURE_COMPONENTS, cabinet_name, file_id,
                                       plan_media, write_cabinet)


def _builds(builds: Path) -> Path:
    builds = Path(builds).resolve(strict=True)
    if builds.name != 'Builds' or not builds.is_dir() or builds.is_symlink():
        raise RuntimeError('Windows MSI requires the canonical sibling Builds directory')
    return builds


def _stage(builds: Path) -> Path:
    return application_root() / 'Toolchains/WindowsMSI'


def _sha(path: Path) -> str:
    value = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            value.update(block)
    return value.hexdigest()


def _check_tools(builds: Path) -> None:
    """Publish requires Test's real compiler acceptance, never installs tools."""
    stage = _stage(builds)
    proof = stage / 'msi-preflight.json'
    if proof.is_symlink():
        raise RuntimeError('Symlinked Windows MSI Test receipt')
    try:
        record = json.loads(proof.read_text('utf-8'))
    except (OSError, ValueError):
        record = {}
    smoke = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/Smoke/InstallerSmoke.msi'
    if (record.get('schema') != SCHEMA or record.get('status') != 'passed' or
            record.get('wixl_package_version') != WIXL_PACKAGE_VERSION or
            not record.get('wixl_version') or not record.get('external_media_verified') or
            not smoke.is_file() or smoke.is_symlink() or
            record.get('smoke_sha256') != _sha(smoke) or
            not (builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/TemplateSmoke/CinterForgeTerminal-win.msi').is_file() or
            (builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/TemplateSmoke/CinterForgeTerminal-win.msi').is_symlink() or
            record.get('template_sha256') != _sha(builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/TemplateSmoke/CinterForgeTerminal-win.msi')):
        raise RuntimeError('MSI Test receipt missing or invalid; run ./Cinter test win')
    # Confirm the OCI image whose native wixl/msitools produced the Test receipt
    # is still the staged, pinned toolchain identity. No daemon/start/download.
    from host.windows.windows_environment import WindowsCrossEnvironment
    _, identity = WindowsCrossEnvironment.validate_staged(builds)
    if record.get('image') != identity.get('image'):
        raise RuntimeError('Windows MSI producer image changed; rerun Setup and Test')
    # Wine is not a reliable implementation of the native Windows ARP UI.
    # Require the actual compiled MSI table evidence; native Windows installation
    # and removal are user acceptance, not a simulated Setup gate.
    proof_registration = record.get('template_checks', {}).get('registration', {})
    if (proof_registration.get('arp_install_location') != '[INSTALLDIR]' or
            proof_registration.get('arp_action_type') != 51 or
            proof_registration.get('allusers') != '1' or
            not proof_registration.get('uninstall_supported') or
            not proof_registration.get('start_menu_managed')):
        raise RuntimeError('MSI Test compiled registration acceptance missing; rerun Test')


def _cross(builds: Path, *, setup: bool):
    from host.windows.windows_environment import WindowsCrossEnvironment
    cross = WindowsCrossEnvironment(builds)
    if setup:
        return cross.ensure()
    # Publish must not create/load/download an OCI image or repair dependencies.
    archive_root, identity = WindowsCrossEnvironment.validate_staged(builds)
    cross.image = identity['image']
    cross.provider = 'docker-linux-amd64-wine'
    cross.docker = cross._docker_available()   # may START the existing managed VM
    if not cross._has_image(cross.image):
        raise RuntimeError('Setup Windows cross image is not loaded; run Setup (Publish cannot load it)')
    return cross


class _MacNativeMSITools:
    """Native Apple-Silicon tools from the Setup-owned micromamba prefix."""
    provider = 'host'

    def __init__(self, builds: Path):
        self.bin = application_root() / 'Toolchains/mac/env/bin'

    def path(self, path: Path) -> str:
        return str(path)

    def execute(self, command: list[str], *, cwd: Path, timeout: int = 600):
        import subprocess
        executable = self.bin / command[0]
        if not executable.is_file() or executable.is_symlink():
            raise RuntimeError('Setup-provisioned native MSI tool missing: ' + str(executable))
        env = dict(os.environ, PATH=str(self.bin) + os.pathsep + os.environ.get('PATH', ''))
        return subprocess.run([str(executable), *map(str, command[1:])], cwd=cwd,
                              timeout=timeout, check=False, env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)


def _native_receipt(builds: Path) -> Path:
    return _stage(builds) / 'mac-native-msi-preflight.json'


def _native_compiler(builds: Path) -> _MacNativeMSITools | None:
    """Publish must not install tools; select only Setup-accepted macOS arm64.

    Prior setups have no receipt and use the working Docker fallback unchanged.
    """
    import platform
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        return None
    path = _native_receipt(builds)
    if not path.is_file() or path.is_symlink():
        return None
    try:
        data = json.loads(path.read_text('utf-8'))
        tools = _MacNativeMSITools(builds)
        if (data.get('schema') != 'cinterforge.terminal.native-msi.v3' or
                data.get('status') != 'passed' or
                data.get('version') != '0.106' or not data.get('external_media_verified')):
            return None
        for name in ('wixl', 'msiinfo', 'msiextract', 'msibuild'):
            binary = tools.bin / name
            if not binary.is_file() or binary.is_symlink() or not os.access(binary, os.X_OK):
                return None
            if data['binaries'][name] != _sha(binary):
                return None
        return tools
    except (KeyError, ValueError, TypeError, OSError):
        return None


def _test_mac_native(builds: Path) -> dict | None:
    """Test-only acceptance of the provisioned native ARM64 MSI producer.

    Verify the same smoke, template registration, and cabinet extraction as
    the established Debian compiler before enabling it during Publish.
    """
    import platform
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        return None
    tools = _MacNativeMSITools(builds)
    report = {'schema': 'cinterforge.terminal.native-msi.v3',
              'status': 'failed', 'version': '0.106'}
    proof = _native_receipt(builds)
    try:
        version = tools.execute(['wixl', '--version'], cwd=builds, timeout=30)
        if version.returncode or '0.106' not in (version.stdout or ''):
            raise RuntimeError('Native MSI compiler must be staged msitools 0.106: ' +
                               (version.stdout or '')[-500:])
        report['wixl_version'] = (version.stdout or '').strip()
        report['binaries'] = {name: _sha(tools.bin / name)
                              for name in ('wixl', 'msiinfo', 'msiextract', 'msibuild')}
        work = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/NativeSmoke'
        work.mkdir(parents=True, exist_ok=True)
        readme = work / 'README.txt'
        readme.write_text('CinterForge MSI preflight: actual native wixl MSI cabinet verification.\n',
                          encoding='utf-8')
        smoke = _compile(builds, tools, work=work, sources={'README.txt': readme},
                         release='2026.11.0', smoke=True)
        smoke_checks = _verify_msi(tools, smoke, cwd=work, smoke=True, smoke_file='README.txt')
        template_work = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/NativeTemplateSmoke'
        template_work.mkdir(parents=True, exist_ok=True)
        cmd = template_work / 'Terminal.cmd'
        exe = template_work / 'CinterForge Terminal.exe'
        cmd.write_text('@echo off\r\necho CinterForge MSI template preflight\r\n', encoding='utf-8')
        exe.write_bytes(b'CinterForge MSI template fixture (not executable)')
        template_readme = template_work / 'README.md'
        shutil.copyfile(_authored_readme(), template_readme)
        template = _compile(builds, tools, work=template_work,
                            sources={'Terminal.cmd': cmd, 'CinterForge Terminal.exe': exe,
                                     'README.md': template_readme},
                            release='2026.11.0', smoke=False)
        template_checks = _verify_msi(tools, template, cwd=template_work)
        report.update(status='passed', smoke_sha256=smoke_checks['sha256'],
                      template_sha256=template_checks['sha256'],
                      template_checks=template_checks, external_media_verified=_test_external_media(builds, tools),
                      execution='native-macos-arm64-wixl-x64')
        print('[WINDOWS MSI TEST] PASS native macOS ARM64 wixl 0.106: x64 MSI cabinet, '
              'registration, uninstall actions and shortcut verified', flush=True)
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        proof.parent.mkdir(parents=True, exist_ok=True)
        _atomic_json(proof, report)
    return report


def _run(cross, name: str, command: list[str], *, cwd: Path, timeout: int = 600,
         full_output: bool = False, owned_container: bool = False) -> str:
    # Native wixl/msitools capture diagnostics until each command exits.
    # Emit elapsed-time heartbeats meanwhile, without changing their execution.
    with progress_step(name, prefix='[WINDOWS MSI]'):
        options = {}
        if getattr(cross, 'provider', 'host') != 'host':
            if full_output:
                options['full_output'] = True
            if owned_container:
                options['owned_container'] = True
        result = cross.execute(command, cwd=cwd, timeout=timeout, **options)
        if result.returncode:
            diagnostics = '\n'.join(part for part in
                                    (getattr(result, 'stdout', '') or '',
                                     getattr(result, 'stderr', '') or '') if part)
            raise RuntimeError(f'Windows MSI {name} failed ({result.returncode}): {diagnostics[-4000:]}')
    return result.stdout or ''


def _verify_native_msi_tools(cross, *, cwd: Path) -> str:
    """Require the Setup-pinned native Debian wixl, not the Wine PE32 path."""
    result = cross.execute(['dpkg-query', '-W', '-f=${Version}', 'wixl'],
                           cwd=cwd, timeout=60)
    version = (result.stdout or '').strip()
    if result.returncode or version != WIXL_PACKAGE_VERSION:
        raise RuntimeError('Missing/incompatible native wixl package ' + WIXL_PACKAGE_VERSION +
                           ' in Setup WindowsCross image: ' + version)
    wixl = cross.execute(['wixl', '--version'], cwd=cwd, timeout=60)
    if wixl.returncode or not (wixl.stdout or '').strip():
        raise RuntimeError('Windows MSI Setup cannot execute wixl: ' + str(wixl.stdout or '')[-600:])
    builder = cross.execute(['sh', '-c', 'command -v msibuild'], cwd=cwd, timeout=30)
    if builder.returncode or not (builder.stdout or '').strip():
        raise RuntimeError('Setup Windows cross image lacks msibuild from pinned msitools')
    print('[WINDOWS MSI SETUP] Native wixl ' + version +
          ' ready; building real x64 MSI with Debian msitools', flush=True)
    return (wixl.stdout or '').strip()


def _wix(tag: str, **attrs):
    return ET.Element('{' + NS + '}' + tag, {k: str(v) for k, v in attrs.items()})


def _child(parent, tag, **attrs):
    node = _wix(tag, **attrs)
    parent.append(node)
    return node


def _msi_version(release: str) -> str:
    # Windows Installer only accepts a major version <=255; source uses YYYY.
    match = re.fullmatch(r'(20\d{2})\.(\d{1,2})\.(\d{1,5})', release)
    if not match:
        raise ValueError('Release cannot be mapped to a three-field MSI product version: ' + release)
    year, minor, build = (int(part) for part in match.groups())
    if not (2020 <= year < 2100 and 1 <= minor <= 12 and 0 <= build <= 65535):
        raise ValueError('Release is outside Windows Installer version bounds: ' + release)
    return f'{year - 2000}.{minor}.{build}'


def _product_code(release: str, *, smoke: bool = False) -> str:
    # Stable when the same release is built again; different releases use new
    # ProductCodes while keeping UPGRADE_CODE stable for major upgrades.
    namespace_key = ('smoke/' if smoke else 'win/') + _msi_version(release)
    return str(uuid.uuid5(GUID_NAMESPACE, namespace_key)).upper()


def _installer_artwork() -> dict[str, Path]:
    """Use existing authored branding; Publish never downloads/generates it."""
    folder = Path(__file__).resolve().parents[2] / 'app/build/resources/installer'
    files = {'icon': folder / 'WindowsInstaller.ico',
             'banner': folder / 'WindowsBanner.bmp',
             'dialog': folder / 'WindowsDialog.bmp'}
    for kind, path in files.items():
        if not path.is_file() or path.is_symlink():
            raise RuntimeError('Missing authored Windows MSI ' + kind + ' artwork: ' + str(path))
    return files


def _authored_ui() -> Path:
    """Checked-in WiX 3 UI source; never synthesize dialog XML at runtime."""
    source = (Path(__file__).resolve().parents[2] / 'app/build/resources/installer/WindowsInstallerUI.wxs')
    if not source.is_file() or source.is_symlink():
        raise RuntimeError('Missing authored Windows installer UI: ' + str(source))
    return source


def _authored_license() -> Path:
    """Use the checked-in installer license; never generate it during Build."""
    source = _authored_ui().parent / 'License.rtf'
    if not source.is_file() or source.is_symlink():
        raise RuntimeError('Missing authored Windows installer license: ' + str(source))
    return source


def _authored_readme() -> Path:
    """The installer README is owned by the repository, not generated in code."""
    source = Path(__file__).resolve().parents[2] / 'app/build/resources/installer/README.md'
    if not source.is_file() or source.is_symlink():
        raise RuntimeError('Missing authored installer README: ' + str(source))
    return source


def _windows_readme() -> str:
    return _authored_readme().read_text(encoding='utf-8')


def _document(source_files: dict[str, Path], *, release: str, smoke: bool = False,
              artwork: dict[str, Path] | None = None,
              media: dict[str, int] | None = None) -> bytes:
    """Build a wixl-compatible MSI with stable component/upgrade IDs."""
    ET.register_namespace('', NS)
    root = _wix('Wix')
    product = _child(root, 'Product', Id=_product_code(release, smoke=smoke),
                     Name=('CinterForge MSI Preflight' if smoke else 'CinterForge Terminal'),
                     Language='1033', Version=('1.0.0' if smoke else _msi_version(release)),
                     Manufacturer='CinterForge', UpgradeCode=(str(uuid.uuid5(GUID_NAMESPACE, 'smoke'))
                                                       if smoke else UPGRADE_CODE))
    # The tiny README MSI succeeded with this wixl subset on the BUILDER.
    # 64-bit is selected by `wixl --arch x64` and Win64 components below,
    # not the unsupported WiX `Package Platform` attribute.
    _child(product, 'Package', InstallerVersion='500', Compressed='yes',
           InstallScope='perMachine', Description='CinterForge Terminal installer')
    _child(product, 'MajorUpgrade', DowngradeErrorMessage='A newer version is already installed.')
    if media is None:
        _child(product, 'MediaTemplate', EmbedCab='yes')
    else:
        if set(media) != set(source_files):
            raise RuntimeError('Windows MSI media plan does not cover its inputs')
        for disk in sorted(set(media.values())):
            _child(product, 'Media', Id=str(disk), Cabinet=cabinet_name(disk), EmbedCab='no')
    if not smoke:
        # Let Windows Installer create its own Add/Remove Programs registration.
        # ARPNOREMOVE and ARPSYSTEMCOMPONENT must never be authored.
        # WixUI_Minimal already authors ARPNOMODIFY=1. Duplicating that
        # Property creates a duplicate MSI primary key (libmsi_query_execute).
        _child(product, 'Property', Id='ARPURLINFOABOUT', Value='https://www.cinterforge.com/')
        if artwork is None:
            raise RuntimeError('Windows MSI requires authored installer artwork')
        _child(product, 'Icon', Id='CinterForgeTerminal.ico', SourceFile=str(artwork['icon']))
        _child(product, 'Property', Id='ARPPRODUCTICON', Value='CinterForgeTerminal.ico')
        # Use stock wizard for existing install flow and one authored branded
        # introduction from WindowsInstallerUI.wxs. No WixVariable support needed.
        _child(product, 'UIRef', Id='WixUI_Minimal')
        _child(product, 'UIRef', Id='CinterForgeInstallerUI')
        # The Finish-page checkbox launches the installed README only when the
        # user completes an interactive installation, never on silent install
        # or uninstall. Notepad is part of Windows; no bundled tool needed.
        _child(product, 'Property', Id='WIXUI_EXITDIALOGOPTIONALCHECKBOXTEXT',
               Value='View installation README')
        _child(product, 'Property', Id='WIXUI_EXITDIALOGOPTIONALCHECKBOX', Value='1')
        readme_id = 'F' + hashlib.sha1(b'readme.md').hexdigest()[:28]
        # wixl 0.106 supports MSI EXE_PROPERTY (type 50), not the newer
        # Directory/ExeCommand (type 34) WiX syntax. Set the *full* Notepad
        # path as a type 51 action on the Finish button in checked-in UI.
        _child(product, 'CustomAction', Id='CinterForgeSetNotepadPath',
               Property='CINTERFORGE_NOTEPAD', Value='[SystemFolder]notepad.exe')
        _child(product, 'CustomAction', Id='CinterForgeOpenReadme',
               Property='CINTERFORGE_NOTEPAD',
               ExeCommand='"[#{0}]"'.format(readme_id),
               Execute='immediate', Impersonate='yes', Return='asyncNoWait')
        # wixl 0.106 supports the underlying MSI Type 51 CustomAction. Its
        # <SetProperty> WiX sugar is not consistently implemented by wixl.
        # Resolve INSTALLDIR only after CostFinalize, never at authoring time.
        _child(product, 'CustomAction', Id='SetARPINSTALLLOCATION',
               Property='ARPINSTALLLOCATION', Value='[INSTALLDIR]')
        sequence = _child(product, 'InstallExecuteSequence')
        _child(sequence, 'Custom', Action='SetARPINSTALLLOCATION',
               After='CostFinalize')
    target = _child(product, 'Directory', Id='TARGETDIR', Name='SourceDir')
    if not smoke:
        _child(target, 'Directory', Id='SystemFolder')  # Notepad Finish action
    program = _child(target, 'Directory', Id='ProgramFiles64Folder')
    if not smoke:
        # Standard per-machine Start-menu folder; Wixl generates both create
        # and remove actions for the shortcut tied to the EXE component.
        _child(target, 'Directory', Id='ProgramMenuFolder')
    maker = _child(program, 'Directory', Id='CinterForgeDir', Name='CinterForge')
    install = _child(maker, 'Directory', Id='INSTALLDIR', Name=('MSI Preflight' if smoke else 'CinterForge Terminal'))
    feature = _child(product, 'Feature', Id='MainFeature', Title='CinterForge Terminal', Level='1')
    directories = {(): install}
    feature_part = feature
    for index, (rel, source) in enumerate(sorted(source_files.items())):
        # Keep the existing product and component GUIDs. Large payloads need
        # multiple features; Windows Installer limits components per feature.
        if media is not None and index and index % FEATURE_COMPONENTS == 0:
            feature_part = _child(feature, 'Feature', Id=f'Payload{index // FEATURE_COMPONENTS:03d}',
                                  Title='CinterForge Terminal payload', Level='1', Display='hidden')
        parts = Path(rel).parts
        if (not parts or Path(rel).is_absolute() or '..' in parts or '\\' in rel or
                any(part in ('', '.') for part in parts)):
            raise RuntimeError('Invalid MSI installation member: ' + rel)
        for depth in range(1, len(parts)):
            key = parts[:depth]
            if key not in directories:
                ident = 'D' + hashlib.sha1('/'.join(key).lower().encode()).hexdigest()[:28]
                directories[key] = _child(directories[key[:-1]], 'Directory', Id=ident, Name=parts[depth - 1])
        digest = hashlib.sha1(rel.lower().encode()).hexdigest()[:28]
        identifier = 'C' + digest
        component = _child(directories[parts[:-1]], 'Component', Id=identifier,
                           Guid=str(uuid.uuid5(GUID_NAMESPACE, ('smoke/' if smoke else 'win/') + rel.lower())),
                           Win64='yes')
        file_attrs = {'DiskId': str(media[rel])} if media is not None else {}
        file_node = _child(component, 'File', Id='F' + digest, Name=parts[-1],
                           Source=str(source), KeyPath='yes', **file_attrs)
        if not smoke and rel == 'CinterForge Terminal.exe':
            # The shortcut is owned by this MSI component. RemoveShortcuts is
            # automatically scheduled on MSI uninstall: no free-standing .lnk.
            _child(file_node, 'Shortcut', Id='CinterForgeTerminalStartMenu',
                   Directory='ProgramMenuFolder', Name='CinterForge Terminal',
                   Description='CinterForge Terminal', Advertise='yes',
                   Icon='CinterForgeTerminal.ico', IconIndex='0',
                   WorkingDirectory='INSTALLDIR')
        _child(feature_part, 'ComponentRef', Id=identifier)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _compile(builds: Path, cross, *, work: Path, sources: dict[str, Path],
             release: str, smoke: bool, native_scratch: bool = False,
             media: dict[str, int] | None = None, _seed_only: bool = False,
             expected_hashes: dict[str, str] | None = None) -> Path:
    if media is not None and not _seed_only:
        return _compile_external(builds, cross, work=work, sources=sources,
                                 release=release, smoke=smoke, media=media,
                                 expected_hashes=expected_hashes)
    if media is not None and set(media.values()) != {1}:
        raise RuntimeError("wixl 0.106 accepts only disk 1; use the external-media table producer")
    work.mkdir(parents=True, exist_ok=True)
    # wixl is a native Linux executable: SourceFile attributes use guest POSIX
    # paths. Wine Z: paths and 32-bit Windows utilities are never involved.
    guest_sources = {name: Path(cross.path(source)) for name, source in sources.items()}
    artwork = None if smoke else {kind: Path(cross.path(path))
                                     for kind, path in _installer_artwork().items()}
    xml = _document(guest_sources, release=release, smoke=smoke, artwork=artwork, media=media)
    wxs = work / 'Installer.wxs'
    output = work / ('InstallerSmoke.msi' if smoke else 'CinterForgeTerminal-win.msi')
    wxs.write_bytes(xml)
    # Variable file inventory lives under Builds as before; the installer UI,
    # dialog controls, and image sources are authored in the repository.
    authored_ui = None if smoke else _authored_ui()
    # wixl 0.106 only loads WixUI_Minimal and its stock dialogs when the
    # pre-provisioned UI extension is enabled. No downloads or tool setup.
    ui_args = ([] if smoke else ['--ext', 'ui', '--includedir',
               cross.path(_authored_license().parent), '--define',
               'CinterArtwork=' + cross.path(_authored_ui().parent),
               cross.path(authored_ui)])
    output.unlink(missing_ok=True)
    if native_scratch and cross.provider != 'host':
        # wixl writes an OLE/MSI database. Intermittent libgsf corruption was
        # observed after direct writes to the macOS bind-mounted /builds.
        # Each Docker invocation gets an empty, guest-native scratch directory.
        # Validate the native database BEFORE copying it to the host mount,
        # flush the copy and byte-compare before exiting that same container.
        script = (
            'set -eu\n'
            'scratch=$(mktemp -d /tmp/cinterforge-msi.XXXXXXXX)\n'
            "trap 'rm -rf \"$scratch\"' EXIT\n"
            'input=$1; output=$2; shift 2\n'
            'wixl --arch x64 --output "$scratch/installer.msi" "$input" "$@"\n'
            'msiinfo tables "$scratch/installer.msi" >/dev/null\n'
            'cp "$scratch/installer.msi" "$output"\n'
            'sync "$output"\n'
            'cmp "$scratch/installer.msi" "$output"\n'
        )
        _run(cross, 'wixl native x64 MSI compiler',
             ['sh', '-c', script, 'cinterforge-msi', cross.path(wxs), cross.path(output), *ui_args],
             cwd=work, timeout=1200, owned_container=True)
    else:
        # Test's tiny smoke files retain their existing compiler path.
        _run(cross, 'wixl native x64 MSI compiler',
             ['wixl', '--arch', 'x64', '--output', cross.path(output), cross.path(wxs), *ui_args],
             cwd=work, timeout=1200)
    if not output.is_file() or output.is_symlink() or output.stat().st_size < 1024:
        raise RuntimeError('wixl completed without writing a nonempty MSI: ' + str(output))
    return output


def _msi_idt(cross, msi: Path, *, cwd: Path, name: str):
    """Read the actual compiled table, retaining its IDT schema and all columns."""
    raw = _run(cross, 'read ' + name, ['msiinfo', 'export', cross.path(msi), name],
               cwd=cwd, full_output=True)
    lines = raw.splitlines()
    if len(lines) < 3:
        raise RuntimeError('MSI ' + name + ' table has no IDT header')
    fields = lines[0].split('\t'); types = lines[1].split('\t'); labels = lines[2].split('\t')
    if (not fields or len(set(fields)) != len(fields) or len(fields) != len(types) or
            not labels or labels[0] != name or any(key not in fields for key in labels[1:])):
        raise RuntimeError('MSI ' + name + ' has invalid IDT schema')
    rows = []
    for line in lines[3:]:
        if not line:
            continue
        parts = line.split('\t')
        if len(parts) != len(fields):
            raise RuntimeError('MSI ' + name + ' has malformed IDT row: ' + line[:160])
        rows.append(dict(zip(fields, parts)))
    return tuple(lines[:3]), rows


def _msi_table(cross, msi: Path, *, cwd: Path, name: str) -> list[dict[str, str]]:
    return _msi_idt(cross, msi, cwd=cwd, name=name)[1]


def _payload_metadata(sources: dict[str, Path], *, media: dict[str, int], smoke: bool,
                      seed: dict[str, list[dict[str, str]]], describe) -> dict[str, list[dict[str, str]]]:
    """Expand the small wixl seed's actual database rows into the full payload.

    The pinned wixl 0.106 silently skips File.DiskId other than 1. Do not
    compile the full payload through it. Keep its authored UI, product identity,
    actions and base rows, and generate the payload tables with msibuild instead.
    """
    if set(media) != set(sources) or not sources or set(media.values()) != set(range(1, max(media.values())+1)):
        raise RuntimeError('Invalid external MSI media plan')
    ordered = sorted(sources, key=lambda name: (media[name], name))
    files = []; components = []; ownership = []; file_hashes = []; media_rows = []
    # Seed Directory rows retain the compiled system-folder and INSTALLDIR
    # names; add only path-derived directories, reusing the original stable IDs.
    directories = {row['Directory']: dict(row) for row in seed['Directory']}
    main = next(row for row in seed['Feature'] if row['Feature'] == 'MainFeature')
    features = [dict(main)]; feature = 'MainFeature'
    component_seed = seed['Component'][0]; file_seed = seed['File'][0]
    hash_seed = seed['MsiFileHash'][0]; media_seed = seed['Media'][0]
    if len(seed['Media']) != 1 or media_seed['DiskId'] != '1':
        raise RuntimeError('External MSI seed must have exactly one disk')
    previous_disk = 0
    for index, rel in enumerate(ordered, 1):
        if (index-1) % FEATURE_COMPONENTS == 0 and index != 1:
            feature = f'Payload{(index-1)//FEATURE_COMPONENTS:03d}'
            features.append(dict(main, Feature=feature, Feature_Parent='MainFeature',
                                 Title='CinterForge Terminal payload', Display='0', Level='1',
                                 Attributes='2'))  # follow parent installation state
        parts = rel.split('/'); parent = 'INSTALLDIR'
        for depth in range(1, len(parts)):
            ident = 'D' + hashlib.sha1('/'.join(parts[:depth]).lower().encode()).hexdigest()[:28]
            row = {'Directory': ident, 'Directory_Parent': parent, 'DefaultDir': parts[depth-1]}
            if ident in directories and directories[ident] != row:
                raise RuntimeError('Conflicting MSI directory identity: ' + rel)
            directories[ident] = row; parent = ident
        ident = file_id(rel); component = 'C' + ident[1:]
        guid = '{' + str(uuid.uuid5(GUID_NAMESPACE, ('smoke/' if smoke else 'win/') + rel.lower())).upper() + '}'
        components.append(dict(component_seed, Component=component, ComponentId=guid,
                               Directory_=parent, KeyPath=ident, Condition=''))
        size, md5_words = describe(rel, sources[rel])
        files.append(dict(file_seed, File=ident, Component_=component, FileName=parts[-1],
                          FileSize=str(size), Version='', Language='', Sequence=str(index)))
        ownership.append({'Feature_': feature, 'Component_': component})
        # The hash is required for MSI's unversioned-file repair semantics;
        # SHA-256 is independently checked against the Build by the CAB writer.
        file_hashes.append(dict(hash_seed, File_=ident, Options='0',
                                **{f'HashPart{i}': str(v) for i,v in enumerate(md5_words,1)}))
        disk = media[rel]
        if disk != previous_disk:
            media_rows.append(dict(media_seed, DiskId=str(disk), Cabinet=cabinet_name(disk)))
            previous_disk = disk
        media_rows[-1]['LastSequence'] = str(index)
    result = {'Directory': list(directories.values()), 'Component': components,
              'Feature': features, 'FeatureComponents': ownership,
              'File': files, 'Media': media_rows, 'MsiFileHash': file_hashes}
    if not smoke:
        # The seed has only one feature, but the actual executable can belong
        # to a later feature. Update its advertised shortcut to that owner.
        owner = next(row['Feature_'] for row in ownership
                     if row['Component_'] == 'C' + file_id('CinterForge Terminal.exe')[1:])
        result['Shortcut'] = [dict(row, Target=owner) for row in seed['Shortcut']]
    return result


def _describe_msi_file(path: Path, expected_sha: str | None = None):
    if path.is_symlink() or not path.is_file():
        raise RuntimeError('Invalid MSI input: ' + str(path))
    digest = hashlib.md5(usedforsecurity=False); integrity = hashlib.sha256(); size = 0
    with path.open('rb') as inp:
        for block in iter(lambda: inp.read(4*1024*1024), b''):
            digest.update(block); integrity.update(block); size += len(block)
    if expected_sha is not None and integrity.hexdigest() != expected_sha:
        raise RuntimeError("MSI metadata input changed after Build: " + str(path))
    return size, struct.unpack('<4i', digest.digest())


def _write_idt(path: Path, header, rows):
    fields = header[0].split('\t'); keys = header[2].split('\t')[1:]
    # Sorted primary keys avoid repeated insertion shifts in libmsi.
    with path.open('w', encoding='utf-8', newline='') as out:
        out.write('\r\n'.join(header) + '\r\n')
        for row in sorted(rows, key=lambda r: tuple(r[k] for k in keys)):
            if set(row) != set(fields):
                raise RuntimeError('MSI generated IDT columns differ from compiled seed: ' + path.name)
            values = [row[k] for k in fields]
            if any(any(c in value for c in '\t\r\n\0') for value in values):
                raise RuntimeError('MSI IDT value contains a control character: ' + path.name)
            out.write('\t'.join(values) + '\r\n')


def _compile_external(builds: Path, cross, *, work: Path, sources: dict[str, Path],
                      release: str, smoke: bool, media: dict[str, int],
                      expected_hashes: dict[str, str] | None = None) -> Path:
    """Compile the branded small database, then import complete external-media tables.

    Never give wixl the release's gigabytes or more than one DiskId. Its
    external-cabinet path also discards the cabinet stream it builds in RAM.
    The existing verified Python CAB writer owns all actual payload bytes.
    """
    work.mkdir(parents=True, exist_ok=True)
    if (not sources or set(media) != set(sources) or expected_hashes is None or
            set(expected_hashes) != set(sources)):
        raise RuntimeError('External MSI source/media/hash inventory mismatch')
    seed_names = [sorted(sources)[0]] if smoke else ['CinterForge Terminal.exe', 'README.md', 'Terminal.cmd']
    if any(name not in sources for name in seed_names):
        raise RuntimeError('MSI source inventory missing seed launchers/README')
    placeholder = work / 'SeedPayload.bin'; placeholder.write_bytes(b'CinterForge metadata seed')
    # Explicit seed source names retain stable shortcut and README File IDs.
    seed_sources = {name: placeholder for name in seed_names}
    output = _compile(builds, cross, work=work, sources=seed_sources, release=release,
                      smoke=smoke, native_scratch=cross.provider != 'host',
                      media=dict.fromkeys(seed_names, 1), _seed_only=True)
    names = ['Directory','Component','Feature','FeatureComponents','File','Media','MsiFileHash']
    if not smoke:
        names.append('Shortcut')
    tables = {name: _msi_idt(cross, output, cwd=work, name=name) for name in names}
    for table, column in [('File','Sequence'), ('Media','LastSequence')]:
        header = tables[table][0]
        if header[1].split('\t')[header[0].split('\t').index(column)].lower() != 'i4':
            raise RuntimeError('MSI compiler does not support wide ' + table + '.' + column)
    with progress_step(f'plan MSI metadata ({len(sources)} files)', prefix='[WINDOWS MSI]'):
        rows = _payload_metadata(sources, media=media, smoke=smoke,
                                 seed={n: t[1] for n,t in tables.items()},
                                 describe=lambda rel, path: _describe_msi_file(path, expected_hashes[rel]))
        idts = []
        for name in names:
            path = work / (name + '.idt')
            _write_idt(path, tables[name][0], rows[name]); idts.append(cross.path(path))
    if cross.provider == 'host':
        _run(cross, 'import external MSI tables', ['msibuild', cross.path(output), '-i', *idts],
             cwd=work, timeout=1200)
    else:
        # libmsi writes the OLE database on guest-native storage; copy back
        # only after successful table import and inspection.
        script = ('set -eu\n'
                  'scratch=$(mktemp -d /tmp/cinterforge-msi.XXXXXXXX)\n'
                  "trap 'rm -rf \"$scratch\"' EXIT\n"
                  'output=$1; shift\n'
                  'cp "$output" "$scratch/installer.msi"\n'
                  'msibuild "$scratch/installer.msi" -i "$@"\n'
                  'msiinfo tables "$scratch/installer.msi" >/dev/null\n'
                  'cp "$scratch/installer.msi" "$output"\n'
                  'sync "$output"\n'
                  'cmp "$scratch/installer.msi" "$output"\n')
        _run(cross, 'import external MSI tables', ['sh','-c',script,'cinterforge-msi',cross.path(output),*idts],
             cwd=work, timeout=1200, owned_container=True)
    # Exact round trip, including paths, sizes, sequence, hash and ownership.
    # Do not accept successful process exit as proof of successful import.
    for name in names:
        header, actual = _msi_idt(cross, output, cwd=work, name=name)
        fields = header[0].split('\t')
        expected = Counter(tuple(row[k] for k in fields) for row in rows[name])
        observed = Counter(tuple(row[k] for k in fields) for row in actual)
        if header != tables[name][0] or expected != observed:
            raise RuntimeError(f'External MSI {name} table import differs: '
                               f'{sum((expected-observed).values())} missing/changed, '
                               f'{sum((observed-expected).values())} unexpected/changed')
    return output


def _compiled_media(cross, msi: Path, *, cwd: Path, sources: dict[str, Path],
                    hashes: dict[str, str], media: dict[str, int]) -> dict[str, list]:
    """Use the actual compiler sequence; reject omissions, collisions and misassigned media."""
    rows = _msi_table(cross, msi, cwd=cwd, name='File')
    expected = {file_id(name): name for name in sources}
    if len(rows) != len(expected) or {row['File'] for row in rows} != set(expected):
        actual_ids = {row['File'] for row in rows}
        raise RuntimeError('Compiled Windows MSI File inventory differs from Build: '
                           f'{len(rows)} compiled, {len(expected)} expected; '
                           f'missing={sorted(set(expected)-actual_ids)[:8]}, '
                           f'unexpected={sorted(actual_ids-set(expected))[:8]}')
    rows.sort(key=lambda row: int(row['Sequence']))
    if any(int(row['Sequence']) != i for i, row in enumerate(rows, 1)):
        raise RuntimeError('Compiled Windows MSI has missing/duplicate File sequences')
    media_rows = _msi_table(cross, msi, cwd=cwd, name='Media')
    media_rows.sort(key=lambda row: int(row['DiskId']))
    if [int(row['DiskId']) for row in media_rows] != sorted(set(media.values())):
        raise RuntimeError('Compiled Windows MSI media inventory differs from plan')
    groups = {}; start = 0
    for row in media_rows:
        disk = int(row['DiskId']); last = int(row['LastSequence']); name = cabinet_name(disk)
        if row['Cabinet'] != name or not start < last <= len(rows):
            raise RuntimeError('Compiled Windows MSI media is missing/embedded/invalid: ' + name)
        items = []
        for entry in rows[start:last]:
            ident = entry['File']; rel = expected[ident]; source = sources[rel]; size = source.stat().st_size
            if (media[rel] != disk or int(entry['FileSize']) != size or
                    entry['FileName'].split('|')[-1] != Path(rel).name or
                    entry['Component_'] != 'C' + ident[1:]):
                raise RuntimeError('Compiled Windows MSI File mismatch: ' + rel)
            items.append((ident, source, size, hashes[rel]))
        groups[name] = items; start = last
    if start != len(rows):
        raise RuntimeError('Compiled Windows MSI media omits files')
    components = _msi_table(cross, msi, cwd=cwd, name='FeatureComponents')
    counts = {}; assigned = set()
    for row in components:
        feature = row['Feature_']; component = row['Component_']
        if component in assigned:
            raise RuntimeError('Compiled Windows MSI duplicates component ownership: ' + component)
        assigned.add(component); counts[feature] = counts.get(feature, 0) + 1
    if assigned != {'C' + ident[1:] for ident in expected} or any(n > FEATURE_COMPONENTS for n in counts.values()):
        raise RuntimeError('Compiled Windows MSI feature/component coverage is invalid')
    return groups


def _test_external_media(builds: Path, cross) -> bool:
    """Exercise the actual producer, including branded MSI tables and extraction."""
    root = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI'
    root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='ExternalSmoke-', dir=root) as name:
        work = Path(name)
        payload = {'README.md': b'CinterForge MSI preflight external media\n',
                   'Terminal.cmd': b'@echo off\r\n',
                   'CinterForge Terminal.exe': b'CinterForge MSI template fixture',
                   'Nested/Second.bin': bytes(range(256)) * 300,
                   'Nested/Third.bin': b'third disk payload'}
        sources = {}
        for index, (key, body) in enumerate(payload.items()):
            path = work / f'input-{index}.bin'; path.write_bytes(body); sources[key] = path
        hashes = {key: _sha(path) for key, path in sources.items()}
        media = plan_media({key: path.stat().st_size for key, path in sources.items()}, max_files=1)
        msi = _compile(builds, cross, work=work, sources=sources, release='2026.11.0',
                       smoke=False, media=media, expected_hashes=hashes)
        groups = _compiled_media(cross, msi, cwd=work, sources=sources, hashes=hashes, media=media)
        for cabinet, files in groups.items():
            write_cabinet(work / cabinet, files)
        _verify_msi(cross, msi, cwd=work, smoke=False, smoke_file='README.md')
        extracted_root = work / 'Extracted'
        for key, digest in hashes.items():
            extracted = [path for path in extracted_root.rglob(Path(key).name)
                         if path.relative_to(extracted_root).as_posix().endswith('/' + key)]
            if len(extracted) != 1 or _sha(extracted[0]) != digest:
                raise RuntimeError('External MSI preflight extraction mismatch: ' + key)
        if sum(path.is_file() for path in extracted_root.rglob('*')) != len(payload):
            raise RuntimeError('External MSI preflight extracted unexpected files')
    print('[WINDOWS MSI TEST] PASS branded multi-cabinet MSI compiled and extracted byte-for-byte', flush=True)
    return True


def _verify_registration(cross, msi: Path, *, cwd: Path, smoke: bool) -> dict:
    """Fail before distribution if the MSI cannot register or uninstall."""
    property_rows = _msi_table(cross, msi, cwd=cwd, name='Property')
    props = {row['Property']: row['Value'] for row in property_rows}
    for key in ('ProductName', 'UpgradeCode', 'ProductCode', 'ProductVersion'):
        if not props.get(key):
            raise RuntimeError('MSI missing product identity: ' + key)
    try:
        uuid.UUID(props['ProductCode'].strip('{}'))
    except (ValueError, AttributeError) as exc:
        raise RuntimeError('MSI ProductCode is not a GUID') from exc
    if props.get('ALLUSERS') != '1':
        raise RuntimeError('MSI does not install per machine (ALLUSERS=1)')
    for forbidden in ('ARPSYSTEMCOMPONENT', 'ARPNOREMOVE', 'MSIINSTALLPERUSER'):
        if props.get(forbidden) not in (None, '', '0'):
            raise RuntimeError('MSI suppresses registration or uninstall: ' + forbidden)
    directories = {row['Directory']: row['Directory_Parent']
                   for row in _msi_table(cross, msi, cwd=cwd, name='Directory')}
    if (directories.get('ProgramFiles64Folder') != 'TARGETDIR' or
            directories.get('CinterForgeDir') != 'ProgramFiles64Folder' or
            directories.get('INSTALLDIR') != 'CinterForgeDir'):
        raise RuntimeError('MSI INSTALLDIR does not default beneath ProgramFiles64Folder')
    sequence_rows = _msi_table(cross, msi, cwd=cwd, name='InstallExecuteSequence')
    actions = {row['Action'] for row in sequence_rows}
    mandatory = {'InstallFiles', 'RemoveFiles', 'RegisterUser', 'RegisterProduct',
                 'PublishFeatures', 'PublishProduct', 'ProcessComponents',
                 'InstallFinalize', 'FindRelatedProducts', 'RemoveExistingProducts'}
    missing = mandatory - actions
    if missing:
        raise RuntimeError('MSI cannot register/uninstall: missing actions ' + str(sorted(missing)))
    arp_type = None
    arp_value = None
    if not smoke:
        if props.get('Manufacturer') != 'CinterForge' or props.get('ProductName') != 'CinterForge Terminal':
            raise RuntimeError('MSI missing Add/Remove Programs publisher or display name')
        if props.get('ARPNOMODIFY') != '1' or not props.get('ARPURLINFOABOUT'):
            raise RuntimeError('MSI missing explicit Add/Remove Programs metadata')
        if props.get('ARPPRODUCTICON') != 'CinterForgeTerminal.ico':
            raise RuntimeError('MSI missing CinterForge installed-program icon')
        # The MSI File table column is FileName (not Name).  wixl may
        # encode it as SHORTNAM.MD|README.md; verify both the authored File
        # identifier and the installed long filename, not the source path.
        readme_id = 'F' + hashlib.sha1(b'readme.md').hexdigest()[:28]
        readme_files = [row for row in _msi_table(cross, msi, cwd=cwd, name='File')
                        if row.get('File') == readme_id and
                        row.get('FileName', '').split('|')[-1] == 'README.md']
        if len(readme_files) != 1:
            raise RuntimeError('MSI missing the shared Mac/Windows README')
        custom_actions = _msi_table(cross, msi, cwd=cwd, name='CustomAction')
        location_actions = [row for row in custom_actions
                            if row.get('Action') == 'SetARPINSTALLLOCATION']
        if len(location_actions) != 1:
            raise RuntimeError('MSI missing ARPINSTALLLOCATION assignment')
        action = location_actions[0]
        try:
            arp_type = int(action.get('Type', '-1'))
        except ValueError as exc:
            raise RuntimeError('MSI ARPINSTALLLOCATION action has invalid type') from exc
        arp_value = action.get('Target')
        if (arp_type != 51 or action.get('Source') != 'ARPINSTALLLOCATION' or
                arp_value != '[INSTALLDIR]'):
            raise RuntimeError('MSI ARPINSTALLLOCATION must be Type 51 from [INSTALLDIR]')
        custom_sequence = [row for row in sequence_rows
                           if row.get('Action') == 'SetARPINSTALLLOCATION']
        cost_sequence = [row for row in sequence_rows if row.get('Action') == 'CostFinalize']
        if len(custom_sequence) != 1 or len(cost_sequence) != 1:
            raise RuntimeError('MSI ARPINSTALLLOCATION action not scheduled after CostFinalize')
        try:
            ordered = (int(cost_sequence[0]['Sequence']), int(custom_sequence[0]['Sequence']))
        except (KeyError, ValueError) as exc:
            raise RuntimeError('MSI ARPINSTALLLOCATION action sequence is invalid') from exc
        if not (0 < ordered[0] < ordered[1] < 6000):
            raise RuntimeError('MSI ARPINSTALLLOCATION action must follow CostFinalize before product registration')
        shortcuts = _msi_table(cross, msi, cwd=cwd, name='Shortcut')
        if (len(shortcuts) != 1 or
                shortcuts[0].get('Directory_') != 'ProgramMenuFolder'):
            raise RuntimeError('MSI Start-menu shortcut is not MSI-owned')
        if {'CreateShortcuts', 'RemoveShortcuts'} - actions:
            raise RuntimeError('MSI has no Start-menu shortcut removal action')
        # README launch is two MSI-supported actions: first assign the full
        # SystemFolder Notepad path (type 51), then run it (type 50). No
        # unsupported wixl Directory custom-action attribute or missing Source.
        set_notepad = [row for row in custom_actions
                       if row.get('Action') == 'CinterForgeSetNotepadPath']
        run_readme = [row for row in custom_actions
                      if row.get('Action') == 'CinterForgeOpenReadme']
        if (len(set_notepad) != 1 or
                set_notepad[0].get('Type') != '51' or
                set_notepad[0].get('Source') != 'CINTERFORGE_NOTEPAD' or
                set_notepad[0].get('Target') != '[SystemFolder]notepad.exe'):
            raise RuntimeError('MSI Finish-page Notepad path is not a valid type 51 action')
        if (len(run_readme) != 1 or
                (int(run_readme[0].get('Type', '-1')) & 0x3f) != 50 or
                run_readme[0].get('Source') != 'CINTERFORGE_NOTEPAD' or
                run_readme[0].get('Target') != '"[#{0}]"'.format(readme_id)):
            raise RuntimeError('MSI Finish-page README launch is not a valid type 50 action')
        ui_events = _msi_table(cross, msi, cwd=cwd, name='ControlEvent')
        if not any(row.get('Dialog') == 'CinterForgeWelcome'
                   for row in _msi_table(cross, msi, cwd=cwd, name='Dialog')):
            raise RuntimeError('MSI missing repository-authored welcome dialog')
        # Both events must be on Finish and in this order. Their conditions
        # prevent README launch on uninstall, repair and silent install.
        finish_events = [row for row in ui_events
                         if row.get('Dialog_') == 'ExitDialog' and
                         row.get('Control_') == 'Finish' and
                         row.get('Event') == 'DoAction' and
                         row.get('Argument') in ('CinterForgeSetNotepadPath',
                                                'CinterForgeOpenReadme')]
        if (len(finish_events) != 2 or
                {row['Argument'] for row in finish_events} !=
                    {'CinterForgeSetNotepadPath', 'CinterForgeOpenReadme'} or
                not all('NOT Installed' in row.get('Condition', '') for row in finish_events) or
                (int(next(row['Ordering'] for row in finish_events
                          if row['Argument'] == 'CinterForgeSetNotepadPath')) >=
                 int(next(row['Ordering'] for row in finish_events
                          if row['Argument'] == 'CinterForgeOpenReadme')))):
            raise RuntimeError('MSI Finish must resolve Notepad before opening README')
    return {'product_code': props['ProductCode'], 'allusers': props['ALLUSERS'],
            'default_directory': 'ProgramFiles64Folder/CinterForge/CinterForge Terminal',
            'registration_actions': sorted(mandatory),
            'uninstall_supported': True,
            'start_menu_managed': not smoke,
            'arp_install_location': arp_value,
            'arp_action_type': arp_type,
            'native_windows_install_test': 'required-on-Windows'}


def _verify_msi(cross, msi: Path, *, cwd: Path, smoke_file: str | None = None,
                smoke: bool = False) -> dict:
    # Real MSI table + cabinet inspection; not an in-memory authoring assertion.
    # This does NOT certify native Windows Add/Remove Programs registration.
    tables = _run(cross, 'inspect tables', ['msiinfo', 'tables', cross.path(msi)], cwd=cwd)
    required = {'Property', 'File', 'Component', 'Feature', 'Upgrade', 'Media', 'Directory',
                'InstallExecuteSequence'}
    if not smoke:
        required.update({'Shortcut', 'CustomAction', 'Icon', 'Dialog', 'Control', 'ControlEvent'})
    missing = required - set(tables.split())
    if missing:
        raise RuntimeError('MSI missing Windows Installer tables: ' + str(sorted(missing)))
    registration = _verify_registration(cross, msi, cwd=cwd, smoke=smoke)
    if smoke_file:
        extracted = cwd / 'Extracted'
        if extracted.exists():
            shutil.rmtree(extracted)
        extracted.mkdir()
        _run(cross, 'extract preflight MSI', ['msiextract', '-C', cross.path(extracted), cross.path(msi)],
             cwd=cwd, timeout=180)
        actual = list(extracted.rglob(smoke_file))
        if len(actual) != 1 or 'CinterForge MSI preflight' not in actual[0].read_text('utf-8'):
            raise RuntimeError('MSI preflight cabinet cannot extract its README payload')
    return {'bytes': msi.stat().st_size, 'sha256': _sha(msi),
            'table_count': len(tables.split()), 'upgrade_code_present': True,
            'registration': registration}


def setup(builds: Path) -> dict:
    """Setup-only dependency readiness; never compiles or executes smoke MSIs.

    host.windows.windows_dependencies has already staged the x86-64 producer image.
    This step checks that pinned tooling is present without running tests.
    Test (after Stage) will compile/cabinet-inspect the actual smoke MSIs.
    """
    builds = _builds(builds)
    from host.windows.windows_environment import WindowsCrossEnvironment
    archive, identity = WindowsCrossEnvironment.validate_staged(builds)
    if not archive.is_file() or archive.is_symlink():
        raise RuntimeError('Setup missing pinned Windows MSI producer image')
    import platform
    if platform.system() == 'Darwin' and platform.machine() == 'arm64':
        native = application_root() / 'Toolchains/mac/env/bin'
        for name in ('wixl', 'msiinfo', 'msiextract', 'msibuild'):
            path = native / name
            if not path.is_file() or path.is_symlink():
                raise RuntimeError('Setup missing native MSI tool: ' + str(path))
    print('[WINDOWS MSI SETUP] PASS provisioned compiler/tool closure; real MSI acceptance deferred to Test',
          flush=True)
    return {'ready': True, 'image': identity.get('image'), 'archive': str(archive)}


def test(builds: Path) -> dict:
    """Test-only native compiler + real MSI table/cabinet acceptance.

    All OCI/compiler dependencies must already have been provisioned by Setup.
    A missing image is a hard error here, never an invitation to download.
    """
    builds = _builds(builds)
    stage = _stage(builds)
    stage.mkdir(parents=True, exist_ok=True)
    log = application_root() / 'Logs/CinterForgeTerminal/windows-msi-preflight.json'
    log.parent.mkdir(parents=True, exist_ok=True)
    receipt = stage / 'msi-preflight.json'
    report = {'schema': SCHEMA, 'status': 'failed',
              'compiler': 'debian-wixl', 'wixl_package_version': WIXL_PACKAGE_VERSION}
    try:
        cross = _cross(builds, setup=False)
        work = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/Smoke'
        work.mkdir(parents=True, exist_ok=True)
        report['image'] = str(getattr(cross, 'image', ''))
        report['wixl_version'] = _verify_native_msi_tools(cross, cwd=work)
        readme = work / 'README.txt'
        readme.write_text('CinterForge MSI preflight: actual native wixl MSI cabinet verification.\n',
                          encoding='utf-8')
        output = _compile(builds, cross, work=work,
                          sources={'README.txt': readme}, release='2026.11.0', smoke=True)
        checks = _verify_msi(cross, output, cwd=work, smoke_file='README.txt', smoke=True)
        # Test the MSI schema with actual launcher filenames against the
        # pre-provisioned compiler before Publish.
        template_work = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/TemplateSmoke'
        template_work.mkdir(parents=True, exist_ok=True)
        sample_cmd = template_work / 'Terminal.cmd'
        sample_exe = template_work / 'CinterForge Terminal.exe'
        sample_cmd.write_text('@echo off\r\necho CinterForge MSI template preflight\r\n',
                              encoding='utf-8')
        sample_exe.write_bytes(b'CinterForge MSI template fixture (not executable)')
        template_readme = template_work / 'README.md'
        shutil.copyfile(_authored_readme(), template_readme)
        template = _compile(builds, cross, work=template_work,
                            sources={'Terminal.cmd': sample_cmd,
                                     'CinterForge Terminal.exe': sample_exe,
                                     'README.md': template_readme},
                            release='2026.11.0', smoke=False)
        template_checks = _verify_msi(cross, template, cwd=template_work)
        # Native Windows ARP visibility/uninstall cannot be inferred from Wine.
        # The compiled MSI's property, action, sequence and shortcut tables are
        # the Test gate. Native Windows install/uninstall is separate acceptance.
        # Native macOS arm64 wixl must pass the identical MSI smoke and
        # registration checks before Test marks the MSI path accepted.
        native_acceptance = _test_mac_native(builds)
        report.update(status='passed', smoke_sha256=checks['sha256'],
                      smoke_file=str(output), checks=checks,
                      template_sha256=template_checks['sha256'],
                      template_file=str(template), template_checks=template_checks,
                      external_media_verified=_test_external_media(builds, cross),
                      execution='native-linux-wixl-x64')
        if native_acceptance is not None:
            report['mac_native'] = native_acceptance
        print('[WINDOWS MSI TEST] PASS: native wixl x64 MSI, ARPINSTALLLOCATION, '
              'per-machine registration/uninstall action tables and managed shortcut verified; '
              'native Windows install/uninstall remains external acceptance', flush=True)
    except Exception as error:
        report['error'] = repr(error)
        raise
    finally:
        content = json.dumps(report, indent=2, sort_keys=True) + '\n'
        log.write_text(content, encoding='utf-8')
        receipt.write_text(content, encoding='utf-8')
    return report


@contextmanager
def _publish_lock(builds: Path):
    """One MSI producer at a time; do not race the shared distribution files."""
    import fcntl  # MSI cross-publishing runs on POSIX; keep Windows imports safe.
    directory = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/Publish'
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / '.publish.lock'
    if lock.is_symlink():
        raise RuntimeError('Unsafe symlinked Windows MSI publish lock')
    with lock.open('a+b') as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            # Legacy Publish wrote its MSI database directly into this shared
            # directory. It is unverified scratch, NOT the Distribution MSI.
            for old_name in ('Installer.wxs', 'CinterForgeTerminal-win.msi'):
                old = directory / old_name
                if old.is_symlink():
                    raise RuntimeError('Unsafe symlinked Windows MSI scratch: ' + str(old))
                if old.is_file():
                    old.unlink()
            # Recover abandoned candidates after a crash. A live producer
            # cannot own these while we hold the exclusive publish lock.
            for old in directory.glob('Candidate-*'):
                if old.is_symlink():
                    raise RuntimeError('Unsafe symlinked MSI candidate: ' + str(old))
                if old.is_dir():
                    shutil.rmtree(old)
            yield directory
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _input_fingerprint(release: str, entries: dict[str, dict]) -> str:
    """Identify verified Build bytes, not timestamps or volume metadata.

    Every member has already passed _source(..., verify=True); a new Build
    receipt with identical file hashes must reuse the same verified MSI.
    """
    from host.lifecycle.universal_package import APP_ROOTS
    prefix = APP_ROOTS['win'] + '/'
    payload = {}
    for name, detail in sorted(entries.items()):
        if not name.startswith(prefix):
            raise RuntimeError('Unexpected Windows Build member: ' + name)
        payload[name] = detail['sha256']
    # Source branding and installer README are Publish inputs too: changing
    # artwork or instructions must invalidate the cached distribution MSI.
    payload['(install-readme)'] = hashlib.sha256(_windows_readme().encode('utf-8')).hexdigest()
    payload['(installer-ui.wxs)'] = _sha(_authored_ui())
    payload['(installer-license.rtf)'] = _sha(_authored_license())
    for kind, path in sorted(_installer_artwork().items()):
        payload['(msi-' + kind + ')'] = _sha(path)
    record = {'recipe': PUBLISH_RECIPE, 'release': release,
              'wixl': '0.106', 'files': payload}
    return hashlib.sha256(json.dumps(record, sort_keys=True, separators=(',', ':')).encode()).hexdigest()


def _reuse_installer(builds: Path, *, release: str, fingerprint: str) -> dict | None:
    """Use a prior MSI only when its recorded inputs and final bytes agree."""
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    receipt_path = root / 'windows-msi.json'
    destination = root / 'CinterForgeTerminal-win.msi'
    if receipt_path.is_symlink() or destination.is_symlink() or not destination.is_file():
        return None
    try:
        record = json.loads(receipt_path.read_text('utf-8'))
        if (record.get('schema') != 'cinterforge.terminal.windows-msi.v1' or
                record.get('release') != release or
                record.get('input_fingerprint') != fingerprint or
                record.get('filename') != destination.name or
                record.get('format') != 'msi' or
                record.get('bytes', 0) < 1024 or
                record.get('bytes') != destination.stat().st_size or
                record.get('sha256') != _sha(destination) or not record.get('cabinets')):
            return None
        from host.lifecycle.target_publish import MSI_ZIP_NAME, _zip_contains_msi
        bundle = root / MSI_ZIP_NAME
        if (not bundle.is_file() or bundle.is_symlink() or
                bundle.stat().st_size != record.get('bundle_bytes') or
                _sha(bundle) != record.get('bundle_sha256') or
                not _zip_contains_msi(bundle, sha256=record['sha256'], size=record['bytes'],
                                      cabinets=record['cabinets'])):
            return None
    except (OSError, ValueError, TypeError, KeyError):
        return None
    return record


def _atomic_json(path: Path, value: dict) -> None:
    """Do not leave a truncated receipt that makes a good MSI look reusable."""
    fd, name = tempfile.mkstemp(prefix='Receipt-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as out:
            json.dump(value, out, indent=2, sort_keys=True)
            out.write('\n')
            out.flush()
            os.fsync(out.fileno())
        Path(name).replace(path)
    finally:
        Path(name).unlink(missing_ok=True)


def preflight_media(entries: dict[str, dict]) -> dict[str, int]:
    """Cheap inventory check before unrelated release artifacts are packaged."""
    from host.lifecycle.universal_package import APP_ROOTS
    prefix = APP_ROOTS['win'] + '/'
    sizes = {}
    for name, detail in entries.items():
        if not name.startswith(prefix):
            raise RuntimeError('Unexpected Windows Build member: ' + name)
        sizes[name[len(prefix):]] = detail['stat'][0]
    sizes['README.md'] = _authored_readme().stat().st_size
    media = plan_media(sizes)
    print(f'[WINDOWS MSI PREFLIGHT] {len(media)} files, {len(set(media.values()))} external cabinets', flush=True)
    return media


def publish(builds: Path, *, release: str, entries: dict[str, dict]) -> dict:
    """Publish compiles only if the existing MSI isn't verified for these inputs."""
    builds = _builds(builds)
    from host.lifecycle.unpacked_release import _source
    from host.lifecycle.universal_package import APP_ROOTS
    with _publish_lock(builds) as work:
        _check_tools(builds)  # Setup acceptance only; no downloads or Docker boot
        prefix = APP_ROOTS['win'] + '/'
        sources = {}; hashes = {}
        # Verify the immutable Build inputs even on cache hits. A metadata-only
        # shortcut would allow a changed binary to retain an old MSI.
        for name, detail in sorted(entries.items()):
            if not name.startswith(prefix):
                raise RuntimeError('Unexpected Windows Build member: ' + name)
            rel = name[len(prefix):]
            sources[rel] = _source(builds, name, detail, 'win', verify=True)
            hashes[rel] = detail['sha256']
        if any(item not in sources for item in ('Terminal.cmd', 'CinterForge Terminal.exe')):
            raise RuntimeError('Windows Build receipt lacks launchers required for MSI')
        from host.lifecycle.universal_package import _windows_discovery_member
        discovery = _windows_discovery_member(release).removeprefix(prefix)
        if discovery not in sources:
            raise RuntimeError('Windows MSI Build inputs lack the native Bonjour-compatible Host DLL: ' +
                               discovery)
        with sources[discovery].open('rb') as dll_stream:
            if dll_stream.read(2) != b'MZ':
                raise RuntimeError('Windows MSI Build input is not a PE DLL: ' + discovery)
        if any(name.startswith('DevTools/') for name in sources):
            raise RuntimeError('Windows MSI accidentally includes the optional DevTools bundle')
        readme = work / 'README.md'
        shutil.copyfile(_authored_readme(), readme)
        sources['README.md'] = readme
        hashes['README.md'] = _sha(readme)
        media = plan_media({name: path.stat().st_size for name, path in sources.items()})
        print(f'[WINDOWS MSI] {len(sources)} files in {len(set(media.values()))} bounded offline cabinets', flush=True)
        fingerprint = _input_fingerprint(release, entries)
        cached = _reuse_installer(builds, release=release, fingerprint=fingerprint)
        if cached is not None:
            print('[TERMINAL PUBLISH] Reusing verified Windows MSI (unchanged Build inputs; no Docker)',
                  flush=True)
            return cached
        native = _native_compiler(builds)
        if native is not None:
            print('[TERMINAL PUBLISH] Building MSI with Setup-verified native ARM64 wixl '
                  '(no Docker/QEMU)', flush=True)
            try:
                return _publish_with_backend(builds, release=release, sources=sources,
                                             fingerprint=fingerprint, work=work, cross=native, hashes=hashes, media=media)
            except (OSError, RuntimeError) as error:
                print('[TERMINAL PUBLISH] Native MSI compiler failed; retaining prior installer '
                      'and trying provisioned AMD64 Docker fallback: ' + str(error)[-1500:], flush=True)
        # Old Setup receipts, non-Apple Silicon, or native failures retain the
        # existing provisioned t guest and Linux wixl. Never download in Publish.
        from host.lifecycle.amd64_backend import managed_amd64_backend
        with managed_amd64_backend(builds, setup=False):
            return _publish_with_backend(builds, release=release, sources=sources,
                                         fingerprint=fingerprint, work=work, hashes=hashes, media=media)


def _publish_with_backend(builds: Path, *, release: str,
                          sources: dict[str, Path], fingerprint: str, work: Path,
                          hashes: dict[str, str], media: dict[str, int], cross=None) -> dict:
    """Compile into fresh scratch, verify, then atomically promote."""
    cross = cross if cross is not None else _cross(builds, setup=False)
    # Native wixl creates its OLE database on the actual Mac system disk,
    # not on the external /Volumes/Builds mount; it is verified before copy.
    # The Docker producer retains its guest /tmp scratch implementation.
    native = cross.provider == 'host'
    with tempfile.TemporaryDirectory(prefix='Candidate-', dir=work) as candidate:
        candidate_dir = Path(candidate)
        if native:
            with tempfile.TemporaryDirectory(prefix='NativeMSI-') as scratch:
                compiled = _compile(builds, cross, work=Path(scratch), sources=sources,
                                    release=release, smoke=False, native_scratch=True, media=media,
                                    expected_hashes=hashes)
                built = candidate_dir / compiled.name
                shutil.copyfile(compiled, built)
                if _sha(compiled) != _sha(built):
                    raise RuntimeError('Windows MSI native database changed during copy')
        else:
            built = _compile(builds, cross, work=candidate_dir, sources=sources,
                             release=release, smoke=False, native_scratch=True, media=media,
                             expected_hashes=hashes)
        evidence = _verify_msi(cross, built, cwd=candidate_dir)
        # Verify the compiled MSI File table, not just the authored WiX XML.
        # The File Id encodes the entire expected installed path.
        from host.lifecycle.universal_package import _windows_discovery_member, APP_ROOTS
        discovery = _windows_discovery_member(release).removeprefix(APP_ROOTS['win'] + '/')
        file_id = 'F' + hashlib.sha1(discovery.lower().encode()).hexdigest()[:28]
        matches = [row for row in _msi_table(cross, built, cwd=candidate_dir, name='File')
                   if row.get('File') == file_id and
                   row.get('FileName', '').split('|')[-1] == 'CinterForgePythonHost.dll' and
                   row.get('FileSize') == str(sources[discovery].stat().st_size)]
        if len(matches) != 1:
            raise RuntimeError('Compiled Windows MSI is missing the runtime Bonjour-compatible Host DLL')
        groups = _compiled_media(cross, built, cwd=candidate_dir, sources=sources,
                                 hashes=hashes, media=media)
        cabinets = {}
        for index, (name, files) in enumerate(groups.items(), 1):
            with progress_step(f'cabinet {index}/{len(groups)} {name} ({len(files)} files)',
                               prefix='[WINDOWS MSI]'):
                cabinets[name] = write_cabinet(candidate_dir / name, files)
        destination = builds / 'Applications/CinterForgeTerminal/Distribution/CinterForgeTerminal-win.msi'
        destination.parent.mkdir(parents=True, exist_ok=True)
        from host.lifecycle.target_publish import seal_msi_bundle
        receipt = {'schema': 'cinterforge.terminal.windows-msi.v1', 'release': release,
                   'filename': destination.name, 'sha256': evidence['sha256'],
                   'bytes': evidence['bytes'], 'format': 'msi', 'cabinets': cabinets,
                   'msi_version': _msi_version(release), 'upgrade_code': UPGRADE_CODE,
                   'file_count': len(sources), 'execution': ('native-macos-arm64-wixl-x64' if native
                                                           else 'native-linux-wixl-x64'),
                   'registration': evidence['registration'],
                   'input_fingerprint': fingerprint}
        bundle = seal_msi_bundle(destination.parent, built, receipt)
        receipt.update(bundle_sha256=bundle['sha256'], bundle_bytes=bundle['bytes'])
        # The sealed installer ZIP is the only distributable MSI artifact.
        # Keep the small MSI database for inspection, but no loose CAB copies.
        fd, temp_name = tempfile.mkstemp(prefix='CinterForgeTerminal-win-',
                                         suffix='.msi.partial', dir=destination.parent)
        temp = Path(temp_name)
        try:
            with os.fdopen(fd, 'wb') as output, built.open('rb') as source:
                shutil.copyfileobj(source, output, length=4 * 1024 * 1024)
                output.flush(); os.fsync(output.fileno())
            if temp.stat().st_size != evidence['bytes'] or _sha(temp) != evidence['sha256']:
                raise RuntimeError('Windows MSI database changed during promotion')
            temp.replace(destination)
        finally:
            temp.unlink(missing_ok=True)
    _atomic_json(destination.parent / 'windows-msi.json', receipt)
    print('[TERMINAL PUBLISH] Windows offline MSI and cabinets verified: ' + str(destination.parent), flush=True)
    return receipt


def main() -> int:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--builds', type=Path, required=True)
    args = parser.parse_args()
    setup(args.builds)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())

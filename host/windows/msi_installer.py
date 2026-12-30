"""Native Debian wixl Windows Installer producer for the existing CinterForge lifecycle.

Setup checks pinned compiler dependencies without executing tests.
Test compiles, inspects and extracts a real x64 MSI using staged tools. Publish
uses a small MSI with a native rollback-aware action and the existing ZIP64 payload.
No full application File/Component table, external CAB writer or duplicate compression.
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
import uuid
import xml.etree.ElementTree as ET

from host.lifecycle.setup_progress import progress_step

WIXL_PACKAGE_VERSION = '0.106+repack-1'  # Debian Trixie package provided by msitools source

UPGRADE_CODE = '506BDCC3-BB2B-5035-BC0D-FD99F49F3CB3'
GUID_NAMESPACE = uuid.UUID('e67096da-e7c1-4c25-9a96-68b6eea50ff1')
NS = 'http://schemas.microsoft.com/wix/2006/wi'
SCHEMA = 'cinterforge.terminal.windows-msi-preflight.v10'
# Increment when authored MSI structure or compiler invocation changes.
PUBLISH_RECIPE = 'cinterforge.terminal.windows-msi-publish.v10-canonical-zip64'

PAYLOAD_NAME = "CinterForgeTerminal-win.zip"
HELPER_SOURCE = Path(__file__).with_name("installer_payload.cpp")
PAYLOAD_ACTIONS = {"CFApplyPayload": (3073, "CFApplyPayload"),
                   "CFRemovePayload": (3073, "CFRemovePayload"),
                   "CFRollbackInstall": (3329, "CFRollbackPayload"),
                   "CFRollbackRemove": (3329, "CFRollbackPayload"),
                   "CFCommitPayload": (3585, "CFCommitPayload")}
INSTALL_CONDITION = 'NOT (REMOVE="ALL") AND (NOT Installed OR REINSTALL)'
REMOVE_CONDITION = 'REMOVE="ALL" AND NOT UPGRADINGPRODUCTCODE'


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
            not record.get('wixl_version') or not record.get('payload_verified') or
            not _helper_path(builds).is_file() or _helper_path(builds).is_symlink() or
            record.get('helper_sha256') != _sha(_helper_path(builds)) or
            record.get('helper_source_sha256') != _helper_source_fingerprint() or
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
            not proof_registration.get('start_menu_managed') or
            not proof_registration.get('payload_transaction_verified')):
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
        if (data.get('schema') != 'cinterforge.terminal.native-msi.v4' or
                data.get('status') != 'passed' or
                data.get('version') != '0.106' or not data.get('payload_verified')):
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


def _test_mac_native(builds: Path, payload: dict) -> dict | None:
    """Test-only acceptance of the provisioned native ARM64 MSI producer.

    Verify the same small MSI, registration and ZIP transaction actions as
    the established Debian compiler before enabling it during Publish.
    """
    import platform
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        return None
    tools = _MacNativeMSITools(builds)
    report = {'schema': 'cinterforge.terminal.native-msi.v4',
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
        template = _compile(builds, tools, work=template_work,
                            sources={'README.md': _authored_readme()},
                            release='2026.11.0', smoke=False, payload=payload,
                            helper=_helper_path(builds))
        template_checks = _verify_msi(tools, template, cwd=template_work, payload=payload)
        report.update(status='passed', smoke_sha256=smoke_checks['sha256'],
                      template_sha256=template_checks['sha256'],
                      template_checks=template_checks, payload_verified=True,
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


def _product_code(release: str, *, smoke: bool = False, payload_sha: str = "") -> str:
    # Identical release payloads reuse the ProductCode; a changed payload
    # at the same version is a major upgrade with the same UPGRADE_CODE.
    namespace_key = ('smoke/' if smoke else 'win-zip/') + _msi_version(release)
    if not smoke:
        namespace_key += '/' + payload_sha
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
              payload: dict | None = None, helper: Path | None = None) -> bytes:
    """Build a wixl-compatible MSI with stable component/upgrade IDs."""
    ET.register_namespace('', NS)
    root = _wix('Wix')
    if not smoke and (payload is None or helper is None or set(source_files) != {'README.md'}):
        raise RuntimeError('Windows installer requires the verified ZIP receipt, native helper and only the authored README component')
    product = _child(root, 'Product', Id=_product_code(release, smoke=smoke, payload_sha=payload['sha256'] if payload else ''),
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
    _child(product, 'MediaTemplate', EmbedCab='yes')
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
        # Keep the actual helper inside the MSI's Binary table. No code is
        # executed from the user-writable source directory or from the ZIP.
        _child(product, 'Binary', Id='CFPayload', SourceFile=str(helper))
        condition = _child(product, 'Condition', Message='Windows Installer rollback must be enabled.')
        condition.text = 'NOT RollbackDisabled'
        # Wixl's small, normal MSI is compiled first. Set exact transaction
        # actions and ordering in its existing standard tables below.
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
    for rel, source in sorted(source_files.items()):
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
                           Guid=str(uuid.uuid5(GUID_NAMESPACE, ('smoke/' if smoke else 'win-zip/') + rel.lower())),
                           Win64='yes')
        file_node = _child(component, 'File', Id='F' + digest, Name=parts[-1],
                           Source=str(source), KeyPath='yes')
        if not smoke and rel == 'README.md':
            # The shortcut is owned by this MSI component. RemoveShortcuts is
            # automatically scheduled on MSI uninstall: no free-standing .lnk.
            _child(file_node, 'Shortcut', Id='CinterForgeTerminalStartMenu',
                   Directory='ProgramMenuFolder', Name='CinterForge Terminal',
                   Description='CinterForge Terminal', Advertise='yes',
                   Icon='CinterForgeTerminal.ico', IconIndex='0',
                   WorkingDirectory='INSTALLDIR')
        _child(feature, 'ComponentRef', Id=identifier)
    return ET.tostring(root, encoding='utf-8', xml_declaration=True)


def _compile(builds: Path, cross, *, work: Path, sources: dict[str, Path],
             release: str, smoke: bool, native_scratch: bool = False,
             payload: dict | None = None, helper: Path | None = None) -> Path:
    work.mkdir(parents=True, exist_ok=True)
    # wixl is a native Linux executable: SourceFile attributes use guest POSIX
    # paths. Wine Z: paths and 32-bit Windows utilities are never involved.
    guest_sources = {name: Path(cross.path(source)) for name, source in sources.items()}
    artwork = None if smoke else {kind: Path(cross.path(path))
                                     for kind, path in _installer_artwork().items()}
    xml = _document(guest_sources, release=release, smoke=smoke, artwork=artwork,
                    payload=payload, helper=Path(cross.path(helper)) if helper else None)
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
    if not smoke:
        _author_payload_actions(cross, output, work, payload)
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


def _helper_path(builds: Path) -> Path:
    return builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/Helper/InstallerPayload.dll'


def _rapidjson_headers() -> Path:
    # Reuse CraftMaster's checked-in third-party RapidJSON headers. Test stages
    # the exact headers in Builds because the existing compiler mounts only
    # Terminal and Builds; no new downloaded SDK or parallel runtime.
    path = Path(__file__).resolve().parents[3] / 'cinterforge-craftmaster/app/src/FormatSupport/rapidjson/include'
    if not (path / 'rapidjson/document.h').is_file():
        raise RuntimeError('Missing current CraftMaster RapidJSON headers required by the Windows installer')
    return path


def _helper_source_fingerprint() -> str:
    h = hashlib.sha256(HELPER_SOURCE.read_bytes())
    for path in sorted(_rapidjson_headers().rglob('*.h')):
        h.update(path.relative_to(_rapidjson_headers()).as_posix().encode() + b'\0' + path.read_bytes())
    return h.hexdigest()


def _build_helper(builds: Path, cross) -> Path:
    destination = _helper_path(builds)
    destination.parent.mkdir(parents=True, exist_ok=True)
    headers = destination.parent / 'Headers'
    from host.lifecycle.server_sdk import import_member
    cleanup = import_member('Common.Hosting.filesystem').remove_generated_tree
    if headers.exists():
        cleanup(headers)
    shutil.copytree(_rapidjson_headers(), headers)
    pending = destination.with_suffix('.pending.dll')
    pending.unlink(missing_ok=True)
    try:
        _run(cross, 'compile native ZIP64 custom action', [
            'x86_64-w64-mingw32-g++', '-std=c++17', '-O2', '-shared', '-static',
            '-static-libgcc', '-static-libstdc++', '-DLIBARCHIVE_STATIC', '-D_WIN32_WINNT=0x0601',
            '-I' + cross.path(headers), cross.path(HELPER_SOURCE), '-o', cross.path(pending),
            '/usr/x86_64-w64-mingw32/lib/libarchive.a', '/usr/x86_64-w64-mingw32/lib/libz.a',
            '-lmsi', '-lshell32', '-lole32', '-luuid', '-lws2_32', '-ladvapi32', '-lbcrypt', '-lcrypt32',
        ], cwd=destination.parent, timeout=600)
        exports = _run(cross, 'inspect custom action DLL',
                       ['x86_64-w64-mingw32-objdump', '-p', cross.path(pending)],
                       cwd=destination.parent, full_output=True)
        if not all(entry in exports for entry in ('CFApplyPayload','CFRemovePayload','CFRollbackPayload','CFCommitPayload','CFValidateDestination')):
            raise RuntimeError('Missing native MSI custom action exports')
        imports = re.findall(r'DLL Name:\s*(\S+)', exports, re.I)
        if not imports or any(re.match(r'lib(archive|gcc|stdc|winpthread|z)', x, re.I) for x in imports):
            raise RuntimeError('Installer helper is not a self-contained native DLL: ' + str(imports))
        pending.replace(destination)
    finally:
        pending.unlink(missing_ok=True)
        # Headers are a disposable staging copy, never another source owner.
        cleanup(headers)
    return destination


def _action_rows(payload: dict, sequence: dict[str, int]) -> tuple[list[dict], list[dict]]:
    """Exact MSI actions. Rollback is scheduled before each deferred mutation."""
    apply_data = '[INSTALLDIR]|[SourceDir]' + PAYLOAD_NAME + '|' + '|'.join(
        str(payload[k]) for k in ('sha256','release','bytes','files'))
    install, remove = INSTALL_CONDITION, REMOVE_CONDITION
    actions, scheduled = [], []
    def schedule(name, kind, source, value, condition, position):
        actions.append({'Action': name, 'Type': str(kind), 'Source': source, 'Target': value})
        scheduled.append({'Action': name, 'Condition': condition, 'Sequence': str(position)})
    def add(name, condition, pos, value='[INSTALLDIR]'):
        kind, entry = PAYLOAD_ACTIONS[name]
        schedule('Set' + name, 51, name, value, condition, pos)
        schedule(name, kind, 'CFPayload', entry, condition, pos + 1)
    # Before MSI's own InstallFiles can write, reject a redirected INSTALLDIR.
    schedule('CFValidateDestination', 1, 'CFPayload', 'CFValidateDestination', '1', sequence['InstallValidate'] + 2)
    # ResolveSource is needed only for install/repair, never uninstall.
    scheduled.append({'Action':'ResolveSource','Condition':install,
                      'Sequence':str(sequence['InstallValidate'] + 1)})
    # Remove old related products in the transaction before these actions.
    add('CFRollbackRemove', remove, sequence['RemoveFiles'] - 10)
    add('CFRemovePayload', remove, sequence['RemoveFiles'] - 8)
    add('CFRollbackInstall', install, sequence['InstallFiles'] + 10)
    add('CFApplyPayload', install, sequence['InstallFiles'] + 12, apply_data)
    add('CFCommitPayload', '(' + install + ') OR (' + remove + ')', sequence['InstallFiles'] + 14)
    return actions, scheduled


def _author_payload_actions(cross, msi: Path, work: Path, payload: dict) -> None:
    # The pinned wixl implements small standard MSI tables; keep only the
    # necessary explicit ordering/shortcut/major-upgrade edits. No File,
    # Component, Feature, Media or CAB table rewriting.
    tables = {name: _msi_idt(cross, msi, cwd=work, name=name)
              for name in ('CustomAction','InstallExecuteSequence','Shortcut','Upgrade')}
    seq = tables['InstallExecuteSequence'][1]
    order = {r['Action']:int(r['Sequence']) for r in seq}
    actions, schedule = _action_rows(payload, order)
    if any(r['Action'] in {x['Action'] for x in actions} for r in tables['CustomAction'][1]):
        raise RuntimeError('Duplicate installer custom action')
    # Allow replacement of the previously broken MSI with the same release
    # version and newer ZIP bytes. Downgrades remain blocked.
    version = _msi_version(payload['release'])
    upgrades = tables['Upgrade'][1]
    upgrade_rows = [r for r in upgrades if r.get('VersionMax') == version and r.get('VersionMin') in ('', None, '0.0.0')]
    downgrade_rows = [r for r in upgrades if r.get('VersionMin') == version and not r.get('VersionMax')]
    if len(upgrade_rows) != 1 or len(downgrade_rows) != 1:
        raise RuntimeError('Unexpected wixl MajorUpgrade table')
    upgrade_rows[0]['Attributes'] = str(int(upgrade_rows[0]['Attributes']) | 0x200)
    downgrade_rows[0]['Attributes'] = str(int(downgrade_rows[0]['Attributes']) & ~0x100)
    existing = next(r for r in seq if r['Action'] == 'RemoveExistingProducts')
    existing['Sequence'] = str(order['InstallInitialize'] + 1)
    seq[:] = [r for r in seq if r['Action'] != 'ResolveSource'] + schedule
    if len({r['Action'] for r in seq}) != len(seq) or len({r['Sequence'] for r in seq if int(r['Sequence']) > 0}) != len([r for r in seq if int(r['Sequence']) > 0]):
        raise RuntimeError('Installer action sequence collision')
    shortcut = tables['Shortcut'][1]
    if len(shortcut) != 1:
        raise RuntimeError('Expected one MSI-owned shortcut')
    # The wixl seed authors the shortcut on the README component; convert its
    # advertised Feature target into the actual extracted executable path.
    shortcut[0]['Target'] = '[INSTALLDIR]CinterForge Terminal.exe'
    ca = tables['CustomAction'][1]
    columns = tables['CustomAction'][0][0].split('\t')
    ca.extend({**dict.fromkeys(columns, ''), **r} for r in actions)
    idts = []
    for name, (header, rows) in tables.items():
        path = work / (name + '.idt'); _write_idt(path, header, rows); idts.append(cross.path(path))
    if cross.provider == 'host':
        _run(cross, 'author small MSI transaction tables', ['msibuild', cross.path(msi), '-i', *idts], cwd=work)
    else:
        script = ('set -eu; scratch=$(mktemp -d /tmp/cinterforge-msi.XXXXXXXX); '
                  'trap \'rm -rf "$scratch"\' EXIT; output=$1; shift; '
                  'cp "$output" "$scratch/installer.msi"; msibuild "$scratch/installer.msi" -i "$@"; '
                  'msiinfo tables "$scratch/installer.msi" >/dev/null; cp "$scratch/installer.msi" "$output"; '
                  'sync "$output"; cmp "$scratch/installer.msi" "$output"')
        _run(cross, 'author small MSI transaction tables', ['sh','-c',script,'cinterforge-msi',cross.path(msi),*idts], cwd=work, owned_container=True)
    for name, (header, expected) in tables.items():
        actual_header, actual = _msi_idt(cross, msi, cwd=work, name=name)
        fields = header[0].split('\t')
        as_rows = lambda rows: sorted(tuple(row[k] for k in fields) for row in rows)
        if actual_header != header or as_rows(actual) != as_rows(expected):
            raise RuntimeError('Compiled MSI transaction table differs: ' + name)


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
                smoke: bool = False, payload: dict | None = None) -> dict:
    # Real MSI table + cabinet inspection; not an in-memory authoring assertion.
    # This does NOT certify native Windows Add/Remove Programs registration.
    tables = _run(cross, 'inspect tables', ['msiinfo', 'tables', cross.path(msi)], cwd=cwd)
    required = {'Property', 'File', 'Component', 'Feature', 'Upgrade', 'Media', 'Directory',
                'InstallExecuteSequence'}
    if not smoke:
        required.update({'Shortcut', 'CustomAction', 'Binary', 'Icon', 'Dialog', 'Control', 'ControlEvent', 'LaunchCondition'})
    missing = required - set(tables.split())
    if missing:
        raise RuntimeError('MSI missing Windows Installer tables: ' + str(sorted(missing)))
    registration = _verify_registration(cross, msi, cwd=cwd, smoke=smoke)
    if not smoke:
        if not any(r.get('Condition') == 'NOT RollbackDisabled' for r in _msi_table(cross, msi, cwd=cwd, name='LaunchCondition')):
            raise RuntimeError('MSI must require rollback')
        if payload is None:
            raise RuntimeError('Missing expected installer ZIP receipt')
        actions = {r['Action']:r for r in _msi_table(cross, msi, cwd=cwd, name='CustomAction')}
        seq = {r['Action']:int(r['Sequence']) for r in _msi_table(cross, msi, cwd=cwd, name='InstallExecuteSequence')}
        expected, scheduled = _action_rows(payload, seq)
        for r in expected:
            if any(actions.get(r['Action'], {}).get(k) != v for k,v in r.items()):
                raise RuntimeError('Compiled MSI missing ZIP transaction action: ' + r['Action'])
        for r in scheduled:
            if seq.get(r['Action']) != int(r['Sequence']):
                raise RuntimeError('Compiled MSI ZIP transaction order is incorrect: ' + r['Action'])
        files = _msi_table(cross, msi, cwd=cwd, name='File')
        components = _msi_table(cross, msi, cwd=cwd, name='Component')
        if len(files) != 1 or len(components) != 1 or files[0]['FileName'].split('|')[-1] != 'README.md':
            raise RuntimeError('Windows application payload must never be expanded into MSI File/Component records')
        if any(not r.get('Cabinet', '').startswith('#') for r in _msi_table(cross, msi, cwd=cwd, name='Media')):
            raise RuntimeError('Unexpected external MSI cabinet')
        shortcut = _msi_table(cross, msi, cwd=cwd, name='Shortcut')
        if shortcut[0].get('Target') != '[INSTALLDIR]CinterForge Terminal.exe':
            raise RuntimeError('MSI shortcut does not target the extracted executable')
        if not seq['InstallValidate'] < seq['CFValidateDestination'] < seq['InstallInitialize'] < seq['RemoveExistingProducts'] < seq['CFRollbackRemove'] < seq['RemoveFiles'] < seq['InstallFiles'] < seq['CFRollbackInstall'] < seq['CFApplyPayload'] < seq['CFCommitPayload'] < seq['InstallFinalize']:
            raise RuntimeError('MSI payload actions are outside the installation transaction')
        registration['payload_transaction_verified'] = True
    if smoke_file:
        extracted = cwd / 'Extracted'
        if extracted.exists():
            from host.lifecycle.server_sdk import import_member
            import_member('Common.Hosting.filesystem').remove_generated_tree(extracted)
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
    """Test-only native compiler + real small MSI and transaction table acceptance.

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
        # Compile the real ZIP-backed MSI template and inspect its native
        # actions with the pre-provisioned compiler before Publish.
        template_work = builds / 'Intermediates/CinterForgeTerminal/WindowsMSI/TemplateSmoke'
        template_work.mkdir(parents=True, exist_ok=True)
        helper = _build_helper(builds, cross)
        payload = _test_payload(template_work)
        template = _compile(builds, cross, work=template_work,
                            sources={'README.md': _authored_readme()},
                            release=payload['release'], smoke=False, helper=helper, payload=payload)
        template_checks = _verify_msi(cross, template, cwd=template_work, payload=payload)
        native_acceptance = _test_mac_native(builds, payload)
        report.update(status='passed', smoke_sha256=checks['sha256'],
                      smoke_file=str(output), checks=checks,
                      template_sha256=template_checks['sha256'],
                      template_file=str(template), template_checks=template_checks,
                      payload_verified=True, helper_sha256=_sha(helper),
                      helper_source_sha256=_helper_source_fingerprint(),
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
                    from host.lifecycle.server_sdk import import_member
                    import_member('Common.Hosting.filesystem').remove_generated_tree(old)
            yield directory
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def _input_fingerprint(release: str, payload: dict, helper: Path) -> str:
    inputs = {'recipe':PUBLISH_RECIPE, 'release':release, 'payload':payload,
              'helper':_sha(helper), 'readme':_sha(_authored_readme()),
              'ui':_sha(_authored_ui()), 'license':_sha(_authored_license()),
              'artwork':{k:_sha(v) for k,v in _installer_artwork().items()}}
    return hashlib.sha256(json.dumps(inputs,sort_keys=True).encode()).hexdigest()


def _reuse_installer(builds: Path, *, release: str, fingerprint: str, payload: dict) -> dict | None:
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    receipt_path = root / 'windows-msi.json'; destination = root / 'CinterForgeTerminal-win.msi'
    if receipt_path.is_symlink() or destination.is_symlink() or not destination.is_file():
        return None
    try:
        record = json.loads(receipt_path.read_text('utf-8'))
        if (record.get('schema') != 'cinterforge.terminal.windows-msi.v2' or
                record.get('release') != release or record.get('input_fingerprint') != fingerprint or
                record.get('payload') != payload or record.get('filename') != destination.name or
                record.get('bytes') != destination.stat().st_size or record.get('sha256') != _sha(destination)):
            return None
        from host.lifecycle.target_publish import MSI_ZIP_NAME, _zip_contains_msi
        bundle = root / MSI_ZIP_NAME
        if (not bundle.is_file() or bundle.is_symlink() or bundle.stat().st_size != record.get('bundle_bytes') or
                _sha(bundle) != record.get('bundle_sha256') or not _zip_contains_msi(bundle, sha256=record['sha256'], size=record['bytes'], payload=payload)):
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


def preflight_payload(entries: dict[str, dict]) -> None:
    """Reject unsafe/ambiguous Windows paths without imposing CAB size limits."""
    prefix = 'CinterForge Terminal/'
    aliases = {}; names = set(entries)
    reserved = {'CON','PRN','AUX','NUL', *(f'COM{i}' for i in range(1,10)), *(f'LPT{i}' for i in range(1,10))}
    if not entries:
        raise RuntimeError('Empty Windows release inventory')
    for name, detail in entries.items():
        if not name.startswith(prefix):
            raise RuntimeError('Unexpected Windows Build member: ' + name)
        parts = name.split('/')
        if len(parts) < 2 or any(not part or part in ('.','..') or part.rstrip(' .') != part or
               any(c in part for c in '\\:*?"<>|') or any(ord(c)<32 for c in part) or
               part.split('.')[0].upper() in reserved for part in parts):
            raise RuntimeError('Unsafe Windows ZIP member: ' + name)
        for i in range(1,len(parts)+1):
            path = '/'.join(parts[:i]); key = path.casefold()
            if (i < len(parts) and path in names) or aliases.setdefault(key,path) != path:
                raise RuntimeError('Ambiguous Windows ZIP path: ' + path)
        if type(detail.get('bytes')) is not int or detail['bytes'] < 0:
            raise RuntimeError('Invalid Windows ZIP member size: ' + name)


def _test_payload(work: Path) -> dict:
    # Real small ZIP64 fixture, used only for compiler/template acceptance.
    from host.lifecycle.universal_package import _write_release_zip, APP_ROOTS, WINDOWS_SHELL_PREFIX, WINDOWS_SHELL_REQUIRED, _windows_discovery_member
    release = '2026.11.0'
    files = {WINDOWS_SHELL_PREFIX + name: b'MZfixture' for name in WINDOWS_SHELL_REQUIRED}
    files[_windows_discovery_member(release)] = b'MZfixture'
    files[APP_ROOTS['win'] + '/CinterForge Terminal.exe'] = b'MZfixture'
    files[APP_ROOTS['win'] + '/Terminal.cmd'] = b'@echo off\r\n'
    path = work / PAYLOAD_NAME
    receipt = _write_release_zip(path, files, target='win', release=release, root=APP_ROOTS['win'])
    return {**receipt, 'release':release}


def publish(builds: Path, *, release: str, entries: dict[str, dict], payload: dict) -> dict:
    """Package one tiny MSI around the existing hash-verified Windows ZIP."""
    builds = _builds(builds)
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    path = root / PAYLOAD_NAME
    preflight_payload(entries)
    from host.lifecycle.universal_package import _verify_release_zip
    if (payload.get('filename') != PAYLOAD_NAME or payload.get('files') != len(entries) or
            not path.is_file() or path.is_symlink() or path.stat().st_size != payload.get('bytes') or
            _sha(path) != payload.get('sha256')):
        raise RuntimeError('Canonical Windows product ZIP missing or changed; refusing installer')
    manifest = _verify_release_zip(path, target='win', release=release, hash_files=True)
    if set(manifest['files']) != set(entries) or any(
            row['sha256'] != entries[name]['sha256'] or row['bytes'] != entries[name]['bytes']
            for name,row in manifest['files'].items()):
        raise RuntimeError('Windows ZIP does not match the current Build manifest')
    payload = {k:payload[k] for k in ('filename','bytes','sha256','files')}
    payload['release'] = release
    with _publish_lock(builds) as work:
        _check_tools(builds)
        helper = _helper_path(builds)
        fingerprint = _input_fingerprint(release, payload, helper)
        cached = _reuse_installer(builds, release=release, fingerprint=fingerprint, payload=payload)
        if cached is not None:
            print('[WINDOWS MSI] Reusing verified ZIP64 installer; no compression or CAB generation', flush=True)
            return cached
        native = _native_compiler(builds)
        if native is not None:
            return _publish_with_backend(builds, release=release, payload=payload, fingerprint=fingerprint, work=work, cross=native)
        from host.lifecycle.amd64_backend import managed_amd64_backend
        with managed_amd64_backend(builds, setup=False):
            return _publish_with_backend(builds, release=release, payload=payload, fingerprint=fingerprint, work=work, cross=_cross(builds, setup=False))


def _publish_with_backend(builds: Path, *, release: str, payload: dict, fingerprint: str, work: Path, cross) -> dict:
    root = builds / 'Applications/CinterForgeTerminal/Distribution'
    from host.lifecycle.server_sdk import import_member
    with import_member('Common.Hosting.filesystem').generated_scratch(prefix='Candidate-', dir=work) as directory:
        candidate = Path(directory)
        built = _compile(builds, cross, work=candidate, sources={'README.md':_authored_readme()},
                         release=release, smoke=False, native_scratch=True,
                         payload=payload, helper=_helper_path(builds))
        evidence = _verify_msi(cross, built, cwd=candidate, payload=payload)
        receipt = {'schema':'cinterforge.terminal.windows-msi.v2','release':release,
                   'filename':built.name, 'sha256':evidence['sha256'], 'bytes':evidence['bytes'],
                   'format':'msi', 'payload':payload, 'msi_version':_msi_version(release),
                   'upgrade_code':UPGRADE_CODE, 'file_count':payload['files'], 'component_count':1,
                   'registration':evidence['registration'], 'input_fingerprint':fingerprint,
                   'execution':'native-macos-arm64-wixl-x64' if cross.provider == 'host' else 'native-linux-wixl-x64'}
        from host.lifecycle.target_publish import seal_msi_bundle
        bundle = seal_msi_bundle(root, built, receipt)
        receipt.update(bundle_sha256=bundle['sha256'], bundle_bytes=bundle['bytes'])
        built.replace(root / built.name)
        _atomic_json(root / 'windows-msi.json', receipt)
    print('[WINDOWS MSI] Small MSI + existing application ZIP verified; native Windows acceptance remains required', flush=True)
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

"""Native installed filesystem contract shared by Terminal host and runtime."""
import os
import platform
from pathlib import Path


def application_root(explicit=None, *, create=False):
    """Resolve the one native per-user CinterForge root, without Steam discovery."""
    value = explicit or os.environ.get('CINTERFORGE_ROOT')
    if value:
        root = Path(value).expanduser()
    else:
        system = platform.system()
        home = Path.home()
        if system != 'Windows':
            import pwd
            home = Path(pwd.getpwuid(os.getuid()).pw_dir)
        if system == 'Darwin':
            root = home / 'Library/Application Support/CinterForge'
        elif system == 'Windows':
            root = Path(os.environ.get('LOCALAPPDATA') or home / 'AppData/Local') / 'CinterForge'
        else:
            base = Path(os.environ.get('XDG_DATA_HOME') or home / '.local/share')
            root = base / 'CinterForge'
    if not root.is_absolute() or root.is_symlink() or (root.exists() and not root.is_dir()):
        raise ValueError(f'Unsafe CinterForge application root: {root}')
    if any(part.casefold() == 'steamapps' for part in root.resolve().parts):
        raise ValueError(f'CinterForge root cannot be inside Steam: {root}')
    if create:
        root.mkdir(parents=True, exist_ok=True)
    return root.resolve()


def owner_resources(builds, owner):
    """Resolve owner artifacts from external Builds or the app's sealed resources."""
    base = Path(builds)
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        return base / 'Applications' / owner
    return base / owner


# ServerSDK uses this path in developer Builds and sealed app resources.
MAC_BEDROCK_GUEST = Path('Applications/CinterForgeServer/Dependencies/LinuxKit/mac/arm64')


def projects_root(explicit=None):
    """Default editable Projects; explicit user selections remain supported."""
    configured = explicit or os.environ.get('CINTERFORGE_PROJECTS_ROOT')
    root = Path(configured).expanduser() if configured else application_root() / 'Projects'
    if not root.is_absolute() or any(p.is_symlink() for p in (root, *root.parents)):
        raise ValueError('Unsafe Projects root: ' + str(root))
    return root


# Partition the existing sealed DevTools inventory without relocating any files.
DEVTOOLS_COMPONENTS = ('mac', 'win', 'linux', 'vm-mac', 'vm-guests', '68k', 'shared')


def devtools_component(member):
    """Exactly one owner per existing archive member; reject unknown roots."""
    if member == 'DevTools/README.txt':
        return 'shared'
    prefix = 'DevTools/Builds/Toolchains/'
    if not member.startswith(prefix):
        raise ValueError('Unknown DevTools member: ' + member)
    parts = member[len(prefix):].split('/')
    if len(parts) < 2:
        raise ValueError('Invalid DevTools member: ' + member)
    owner = parts[0]
    if owner == 'mac':
        return 'vm-mac' if parts[1] in ('lima', 'qemu', 'linuxkit') else 'mac'
    if owner in ('Windows', 'WebView2', 'WindowsMSI'):
        return 'win'
    if owner == 'WindowsCross':
        return 'vm-guests'
    if owner == 'Linux':
        return 'linux'
    if owner == 'Retro68':
        return '68k'
    if owner in ('WebView', 'PowerShell', 'Python', 'TargetRunners'):
        return 'shared'
    raise ValueError('Unknown DevTools component: ' + member)


def repair_application_from_bundle(builds, *, log=print):
    """Reconcile the native installation from this launch's intact local bundle.

    No network source, executable replacement in a running installation, or
    user-data deletion. macOS uses the signed bundle as the integrity authority;
    Linux/Windows use the exact Build-owned file inventory.
    """
    import hashlib
    import json
    import plistlib
    import re
    import shutil
    import stat
    import subprocess
    import tempfile

    builds = Path(builds).resolve(strict=True)
    system = platform.system()
    mac = system == 'Darwin'
    source = builds.parents[2] if mac else builds.parent
    name = 'CinterForge Terminal.app' if mac else 'CinterForge Terminal'
    if builds != source / ('Contents/Resources/Builds' if mac else 'Builds') or source.name != name:
        raise RuntimeError(f'Invalid local Terminal distribution layout: {source}')
    if mac:
        with (source / 'Contents/Info.plist').open('rb') as stream:
            release = plistlib.load(stream)['CFBundleVersion']
        def signature(path):
            subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(path)],
                           check=True, capture_output=True, text=True)
            result = subprocess.run(['/usr/bin/codesign', '-dv', '--verbose=4', str(path)],
                                    check=True, capture_output=True, text=True)
            match = re.search(r'^CDHash=([0-9a-f]+)$', result.stderr, re.MULTILINE)
            if not match:
                raise RuntimeError(f'No signed application identity: {path}')
            return match.group(1)
        identity = signature(source)
        def verified(path):
            try:
                return path.is_dir() and not path.is_symlink() and signature(path) == identity
            except (OSError, subprocess.CalledProcessError):
                return False
    else:
        manifest = source / 'InstallManifest.json'
        payload = manifest.read_bytes()
        inventory = json.loads(payload)
        release = inventory['release']
        if inventory.get('schema') != 'cinterforge.native-install.v1' or inventory.get('platform') != ('win' if system == 'Windows' else 'linux'):
            raise RuntimeError(f'Invalid native application inventory: {manifest}')
        files = inventory['files']
        seen = set()
        for record in files:
            relative = record['path']
            parts = relative.split('/')
            if (not parts or any(not part or part in ('.', '..', '__MACOSX', '.DS_Store') or '\\' in part or ':' in part for part in parts)
                    or relative.casefold() in seen or relative == 'InstallManifest.json'
                    or type(record['bytes']) is not int or record['bytes'] < 0
                    or record['mode'] not in (0o644, 0o755)
                    or not re.fullmatch(r'[0-9a-f]{64}', record['sha256'])):
                raise RuntimeError(f'Invalid native application member: {relative}')
            seen.add(relative.casefold())
        if not seen:
            raise RuntimeError('Empty native application inventory')
        def verified(path):
            if not path.is_dir() or path.is_symlink():
                return False
            installed_manifest = path / 'InstallManifest.json'
            if not installed_manifest.is_file() or installed_manifest.is_symlink() or installed_manifest.read_bytes() != payload:
                return False
            for record in files:
                member = path.joinpath(*record['path'].split('/'))
                if (not member.is_file() or member.stat().st_size != record['bytes']
                        or any(part.is_symlink() for part in (member, *member.parents) if part != path and part.is_relative_to(path))):
                    return False
                if system != 'Windows' and stat.S_IMODE(member.stat().st_mode) != record['mode']:
                    return False
                with member.open('rb') as stream:
                    if hashlib.file_digest(stream, 'sha256').hexdigest() != record['sha256']:
                        return False
            return True
        if not verified(source):
            raise RuntimeError(f'Local Terminal application is damaged: {source}; launch intact local distribution media')
    if not re.fullmatch(r'[0-9]+(?:\.[0-9]+)+', release):
        raise RuntimeError(f'Invalid native release identity: {release}')
    destination = application_root(create=True) / 'Applications' / ('macOS' if mac else system) / 'CinterForge Terminal' / release / name
    if any(part.is_symlink() for part in (destination, *destination.parents)):
        raise RuntimeError(f'Unsafe native installation path: {destination}')
    if destination == source or verified(destination):
        log(f'[Install] Verified local Terminal {release}: {destination}')
        return destination
    destination.parent.mkdir(parents=True, exist_ok=True)
    log(f'[Install] Installing or repairing Terminal {release} from {source}')
    with tempfile.TemporaryDirectory(prefix='Install-', dir=destination.parent) as work:
        candidate = Path(work) / name
        if mac:
            subprocess.run(['/usr/bin/ditto', str(source), str(candidate)], check=True)
        else:
            candidate.mkdir()
            for record in files:
                relative = record['path']
                target = candidate.joinpath(*relative.split('/'))
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source / relative, target)
                target.chmod(record['mode'])
            (candidate / 'InstallManifest.json').write_bytes(payload)
        if not verified(candidate):
            raise RuntimeError(f'Local application copy failed verification: {candidate}')
        backup = Path(work) / 'Previous'
        if destination.exists():
            destination.rename(backup)
        try:
            candidate.rename(destination)
        except BaseException:
            if backup.exists():
                backup.rename(destination)
            raise
    log(f'[Install] Verified installed Terminal: {destination}')
    return destination

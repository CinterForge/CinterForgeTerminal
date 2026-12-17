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

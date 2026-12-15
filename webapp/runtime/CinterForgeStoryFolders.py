"""Local authoring folders and offline example installation. No remote access."""
from pathlib import Path, PurePosixPath
import os
import shutil
import subprocess
import hashlib
import json
import re
import tempfile

LOBBY = 'STORY-Lets-All-Go-to-the-Lobby'


def debris(name):
    return name in ('.DS_Store', '__MACOSX', '__pycache__', 'Icon\r', '.git') or name.startswith('._') or name.endswith('.pyc')


def empty(root):
    return not any(not debris(p.name) for p in root.iterdir())


def folder(raw):
    p = Path(raw).expanduser()
    if not p.is_absolute() or not p.is_dir():
        raise ValueError('Select an existing absolute folder path')
    p = p.resolve(strict=True)
    if not os.access(p, os.R_OK | os.W_OK | os.X_OK):
        raise ValueError('Select a readable, writable folder: ' + str(p))
    return p


def choose_folder(system, title):
    """Return None on cancellation; manual entry fallback if no OS picker exists."""
    if system == 'mac' and shutil.which('osascript'):
        cmd = ['osascript', '-e', 'POSIX path of (choose folder with prompt "' + title + '")']
    elif system == 'win' and shutil.which('powershell.exe'):
        cmd = ['powershell.exe', '-NoProfile', '-STA', '-Command',
               'Add-Type -AssemblyName System.Windows.Forms; '
               '$d=New-Object System.Windows.Forms.FolderBrowserDialog; '
               '$d.Description="' + title + '"; '
               'if($d.ShowDialog() -eq "OK"){[Console]::WriteLine($d.SelectedPath)}']
    elif shutil.which('zenity'):
        cmd = ['zenity', '--file-selection', '--directory', '--title', title]
    elif shutil.which('kdialog'):
        cmd = ['kdialog', '--title', title, '--getexistingdirectory', str(Path.home())]
    else:
        return {'manual_folder': True}
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=600)
    except subprocess.TimeoutExpired:
        return {'cancelled': True}
    value = result.stdout.strip()
    return {'path': value} if result.returncode == 0 and value else {'cancelled': True}


def lobby_members(stage):
    """Read the exact declared Story closure in a CraftMaster Stage receipt."""
    stage = Path(stage).absolute()
    manifest = stage/'manifest.json'
    if manifest.is_symlink() or manifest.resolve() != manifest or not manifest.is_file():
        raise FileNotFoundError('Missing CraftMaster Lobby Stage: ' + str(manifest))
    doc = json.loads(manifest.read_text('utf-8'))
    if doc.get('schema') != 'cinterforge.craftmaster.stage.v1' or not isinstance(doc.get('files'),dict):
        raise ValueError('Invalid CraftMaster Stage receipt')
    prefix = 'data/Projects/'+LOBBY+'/'
    members = {}
    seen = set()
    for name,digest in doc['files'].items():
        if not name.startswith(prefix): continue
        rel = name[len(prefix):]
        parts = PurePosixPath(rel).parts
        if any(debris(part) for part in parts): continue
        if (not rel or '\\' in rel or ':' in rel or any(p in ('','.','..') for p in rel.split('/')) or
                any(p.endswith((' ','.')) or any(ord(c)<32 for c in p) for p in parts) or
                rel.casefold() in seen or not re.fullmatch(r'[a-f0-9]{64}',digest)):
            raise ValueError('Invalid bundled Lobby member: ' + rel)
        seen.add(rel.casefold())
        source = stage/name
        if source.resolve() != source or not source.is_file() or source.is_symlink():
            raise ValueError('Missing or linked bundled Lobby member: ' + rel)
        members[rel] = (source,digest)
    organized = any(name.startswith('Source/Story/') for name in members)
    if organized and any(name in members for name in ('Source/world.json', 'Source/layout.json', 'Source/people.json', 'Source/things.json')):
        raise ValueError('Mixed Lobby authoring layouts in Stage')
    catalog = 'Source/Story/' if organized else 'Source/'
    packs = ('Source/Minecraft/Java Resources/pack.mcmeta',
             'Source/Minecraft/Bedrock Data/manifest.json',
             'Source/Minecraft/Bedrock Resources/manifest.json') if organized else (
             'Source/java_object_resources/pack.mcmeta', 'Source/bedrock_object_datapack/manifest.json',
             'Source/bedrock_object_resources/manifest.json')
    if not {*(catalog + name + '.json' for name in ('world', 'layout', 'people', 'places', 'things')), *packs} <= members.keys():
        raise RuntimeError('CraftMaster Stage lacks the built-in Lobby; rebuild the owner')
    for pack in ('java_object_datapack', 'java_object_resources'):
        native_name = 'data/'+pack+'/pack.mcmeta'
        native_meta = stage/native_name
        if (not native_meta.is_file() or native_meta.resolve() != native_meta or
                hashlib.sha256(native_meta.read_bytes()).hexdigest() != doc['files'].get(native_name)):
            raise ValueError('Missing or invalid staged shared Java pack: ' + pack)
    for pack in ('bedrock_status_bridge', 'bedrock_terminal_resources'):
        native_name = 'data/'+pack+'/manifest.json'
        native_meta = stage/native_name
        if (not native_meta.is_file() or native_meta.resolve() != native_meta or
                hashlib.sha256(native_meta.read_bytes()).hexdigest() != doc['files'].get(native_name)):
            raise ValueError('Missing or invalid staged native Bedrock pack: ' + pack)
    world = json.loads(members[catalog + 'world.json'][0].read_text('utf-8'))
    if world.get('story_id') != LOBBY or world.get('source') not in members:
        raise ValueError('Invalid bundled Lobby Story identity or source')
    return members


def lobby_asset_members(assets):
    """Resolve the sealed built-in example, independent of external Assets."""
    # Runtime uses the packaged native Stage, not an external Assets library.
    from runtime.CinterForgeCommands import _packaged_craftmaster
    return lobby_members(_packaged_craftmaster().parent.parent)

def lobby_revision(members):
    return hashlib.sha256(json.dumps({name: digest for name, (_, digest) in members.items()},
                                     sort_keys=True).encode('utf-8')).hexdigest()


def install_lobby(assets, projects, *, members=None):
    """Seed the example only when missing; existing Stories are user-owned."""
    projects = Path(projects).absolute()
    destination = projects / LOBBY
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise ValueError('Linked Lobby destination: ' + str(destination))
    if destination.exists() and not destination.is_dir():
        raise ValueError('Lobby destination is not a directory')
    if destination.exists():
        return []
    members = lobby_asset_members(assets) if members is None else members
    with tempfile.TemporaryDirectory(prefix='Lobby-Update-', dir=projects) as temp:
        pending = Path(temp) / 'New'
        pending.mkdir()
        for name, (source, digest) in sorted(members.items()):
            path = pending / name
            path.parent.mkdir(parents=True, exist_ok=True)
            payload = source.read_bytes()
            if hashlib.sha256(payload).hexdigest() != digest:
                raise ValueError('Bundled Lobby changed while installing: ' + name)
            path.write_bytes(payload)
            path.chmod(source.stat().st_mode & 0o777)
        # Publish the fully verified seed in one operation. Never replace an
        # existing nonempty Story, including one created by another instance.
        if destination.exists() or destination.is_symlink():
            if destination.is_dir() and not destination.is_symlink():
                return []
            raise ValueError('Unsafe existing Lobby: '+str(destination))
        try:
            pending.rename(destination)
        except OSError:
            if destination.is_dir() and not destination.is_symlink():
                return []
            raise
    return ['Projects']

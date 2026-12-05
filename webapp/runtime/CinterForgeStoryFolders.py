"""Local authoring folders and offline example installation. No remote access."""
from pathlib import Path, PurePosixPath
import os
import shutil
import subprocess
import hashlib
import json
import re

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


def lobby_stage(builds, assets, system):
    """Resolve the packaged owner, or the existing developer Stage explicitly."""
    assets = Path(assets).resolve()
    if (len(assets.parents) >= 6 and assets.name == 'webapp' and
            assets.parents[2].name == system and assets.parents[3].name == 'Host' and
            assets.parents[4].name == 'Python' and assets.parents[5].name == 'Builds'):
        return assets.parents[5]/'CinterForgeCraftMaster'/system
    return Path(builds)/'CinterForgeCraftMaster/Stage'/system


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
    if not {'Data/world.json','Data/layout.json','Data/people.json','Data/things.json',
            'Data/java_object_datapack/pack.mcmeta','Data/java_object_resources/pack.mcmeta',
            'Data/bedrock_status_bridge/manifest.json','Data/bedrock_terminal_resources/manifest.json'} <= members.keys():
        raise RuntimeError('CraftMaster Stage lacks the built-in Lobby; rebuild the owner')
    world = json.loads(members['Data/world.json'][0].read_text('utf-8'))
    if world.get('story_id') != LOBBY or world.get('source') not in members:
        raise ValueError('Invalid bundled Lobby Story identity or source')
    return members


def install_lobby(stage, projects):
    """Seed the missing Story even in a populated library. Never overwrite it."""
    destination = projects/LOBBY
    if destination.exists() or destination.is_symlink(): return []
    members = lobby_members(stage)
    # Validate every declared byte before installing anything. Ignore undeclared
    # files: the verified Stage, not directory enumeration, is the authority.
    for name,(source,digest) in members.items():
        if hashlib.sha256(source.read_bytes()).hexdigest() != digest:
            raise ValueError('Bundled Lobby SHA-256 mismatch: ' + name)
    written,created = [],[]
    try:
        try: destination.mkdir()
        except FileExistsError: return []
        created.append(destination)
        for name,(source,digest) in sorted(members.items()):
            path = destination/name
            for parent in reversed(path.parents):
                if parent.is_relative_to(destination) and parent not in created:
                    parent.mkdir()
                    created.append(parent)
            payload = source.read_bytes()
            if hashlib.sha256(payload).hexdigest() != digest:
                raise ValueError('Bundled Lobby changed while installing: ' + name)
            with path.open('xb') as handle:
                written.append(path)
                handle.write(payload)
        return ['Projects']
    except BaseException:
        for path in reversed(written): path.unlink(missing_ok=True)
        for path in reversed(created):
            try: path.rmdir()
            except OSError: pass
        raise

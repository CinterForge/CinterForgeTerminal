"""CinterForgeIF — CinterForge Terminal application runtime.

PURPOSE: Infinite Mac/Lagomorph public media links, IF saves and authorized game catalogs; never changes emulator timing.
METHODS: _lagomorph_media_url, _verified_public_hfs_floppy, _if_catalog, _if_story, _if_save_path, _if_load_save, _if_store_save
STARTUP: Loaded by CinterForgeTerminal.py, the sole staged service entry.
SHUTDOWN: The native owner supervises runtime shutdown. Never execute Setup.
DEPENDENCIES: Standard library and directly imported runtime owners; no host/lifecycle imports.
All function bodies and HTTP/CLI interfaces are retained from the Phase 4 source.
"""
from __future__ import annotations
import base64
import hashlib
import ctypes
from collections import deque
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import ipaddress
import json
import mimetypes
import os
from pathlib import Path
import platform
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from typing import Callable
from urllib.parse import unquote, urlsplit, parse_qs, urlparse
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
import zipfile
if os.name != 'nt':
    import fcntl
    import pty
    import select
    import struct
    import termios
from runtime.CinterForgeVM import CinterForgeVM
from runtime.CinterForgeLogging import CinterForgeRuntimeLog
from runtime.CinterForgeCode import CinterForgeCodeWorkspace
from runtime.CinterForgeGuest import CinterForgeGuestSupervisor



def _lagomorph_media_url(builds: Path) -> dict:
    """Select public HTTPS classic HFS media for Infinite Mac.

    Infinite Mac cannot fetch an HTTP loopback image: its disk worker only
    accepts approved HTTPS origins or HTTPS/CORS-enabled sources. The private
    local ISO remains staged in Builds, but is never uploaded automatically.
    """
    from runtime import CinterForgeSettings as _CinterForgeSettings
    config = builds / 'Applications/CinterForgeTerminal/Input/Lagomorph/CDROM_URL.txt'
    value = os.environ.get('CINTER_LAGOMORPH_CDROM_URL', '').strip()
    if not value and config.is_file():
        if config.is_symlink() or config.stat().st_size > 2048:
            raise ValueError('Unsafe Lagomorph CD-ROM URL configuration')
        value = config.read_text(encoding='utf-8').strip()
    if not value:
        # Published, range/CORS-verified production disk. This object is independent
        # of the four release ZIPs, and must also work from the packaged app's
        # resource-only Builds directory (which has no local publish receipt).
        release = _CinterForgeSettings.ASSETS.parent.name
        if not __import__('re').fullmatch(r'20[0-9]{2}\.[0-9]{2}\.[0-9]{2}', release):
            release = '2026.11.23'
        value = ('https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/'
                 + release + '/Lagomorph-Quadra650.iso')
    parsed = urlsplit(value)
    host = (parsed.hostname or '').lower()
    if (parsed.scheme != 'https' or not host or parsed.username or parsed.password or
            parsed.fragment or any(ch.isspace() for ch in value) or
            host in ('localhost', 'localhost.localdomain') or
            host.endswith(('.localhost', '.local', '.internal')) or not parsed.path.lower().endswith(('.iso', '.img', '.toast', '.bin'))):
        raise ValueError('Lagomorph CD-ROM URL must be a public HTTPS disk-image URL')
    try:
        ip = ipaddress.ip_address(host)
    except ValueError:
        pass
    else:
        if not ip.is_global:
            raise ValueError('Lagomorph CD-ROM URL cannot use a private or loopback address')
    # Only use the floppy pair if both have actually been published. Never
    # point Infinite Mac at inferred/stale objects. The hosted application
    # may have been staged before the public media was uploaded.
    result = {'configured': True, 'url': value}
    if host == 'cinterforge.ucreg.io' and value.endswith('/Lagomorph-Quadra650.iso'):
        names = ('Lagomorph-Application-1440K.img', 'Lagomorph-Battles-1440K.img')
        urls = [value.rsplit('/', 1)[0] + '/' + name for name in names]
        if all(_verified_public_hfs_floppy(url) for url in urls):
            result['floppies'] = urls
    return result


def _verified_public_hfs_floppy(url: str) -> bool:
    """A narrow public CORS/range check, not an arbitrary remote URL fetch."""
    from urllib.request import Request, urlopen
    from urllib.error import URLError
    try:
        parsed = urlsplit(url)
        if parsed.scheme != 'https' or parsed.hostname != 'cinterforge.ucreg.io':
            return False
        request = Request(url, headers={'Range': 'bytes=1024-1025',
                                        'Origin': 'https://infinitemac.org'})
        with urlopen(request, timeout=1.5) as response:
            cors = response.headers.get('Access-Control-Allow-Origin', '')
            return (response.status == 206 and response.read(2) == b'BD' and
                    cors in ('*', 'https://infinitemac.org'))
    except (OSError, URLError, ValueError):
        return False


def _infinitemac_media_url() -> dict:
    """Return the beta app disk with the same trusted HTTPS mount path as Lagomorph.

    Publish owns the authenticated R2 read-back, public HFS signature, byte
    ranges and CORS checks. Do not make every emulator launch depend on a
    second host-side CDN request: Lagomorph supplies its validated HTTPS URL
    directly to Infinite Mac's disk_url mount as well.
    """
    return {
        'configured': True,
        'url': ('https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/'
                'beta/CinterForgeTerminal.68k.img'),
    }


def _if_project_command(project_name: str) -> str:
    # Match the Server-owned University registry alias. Preserve existing
    # project commands for all other discovered local stories.
    return 'craftu' if project_name.casefold() == 'story-craftmaster-university' else project_name.casefold()


def _if_project_dirs(storage: Path | None, workspace_roots=()) -> list[Path]:
    """Read existing project roots only; never create developer Builds at runtime."""
    roots = []
    for workspace in workspace_roots:
        workspace = Path(workspace).resolve()
        if workspace.is_dir() and any(p.is_dir() for p in workspace.glob('STORY-*')) and workspace not in roots:
            roots.append(workspace)
        for candidate in (workspace,):
            projects = candidate / 'Projects'
            if (projects.is_dir() and not any(part.is_symlink() for part in
                    (candidate, projects)) and
                    projects.resolve().is_relative_to(workspace) and
                    projects.resolve() not in roots):
                roots.append(projects.resolve())
    from runtime.CinterForgePaths import projects_root
    if storage is not None and Path(storage).name != 'Builds':
        selected = Path(storage) / 'Projects'
        if selected.is_dir() and not selected.is_symlink() and selected.resolve() not in roots:
            roots.append(selected.resolve())
    projects = projects_root()
    if projects.is_dir() and projects.resolve() not in roots:
        roots.append(projects.resolve())
    return roots


def _if_local_projects(storage: Path | None, workspace_roots=()) -> list[Path]:
    return [project for root in _if_project_dirs(storage, workspace_roots)
            for project in sorted(root.glob('STORY-*'))
            if project.is_dir() and not project.is_symlink()
            and re.fullmatch(r'STORY-[A-Za-z0-9][A-Za-z0-9_-]*', project.name)]


def _if_catalog(storage: Path | None = None, workspace_roots=(), preferred_projects=()) -> dict:
    from runtime import CinterForgeSettings as _CinterForgeSettings
    from runtime.CinterForgeServerResources import if_titles
    data = json.loads(if_titles().read_text(encoding='utf-8'))
    if data.get('schema') != 'cinterforge.terminal.external-if-titles.v1' or len(data.get('titles', [])) != 16:
        raise RuntimeError('Incomplete Terminal IF title manifest')
    result = {Path(item['file']).stem:item for item in data['titles']}
    projects = _if_local_projects(storage, workspace_roots)
    # A successful explicit editor build takes precedence over other copies of
    # the same project, but only while still in an authorized project root.
    preferred = [p for p in preferred_projects if p in projects]
    for project in dict.fromkeys([*preferred, *projects]):
        story = project / 'Story'
        if not story.is_dir() or story.is_symlink():
            continue
        candidates = [p for p in sorted(story.iterdir()) if p.is_file() and not p.is_symlink()
                      and p.suffix.casefold() in ('.z3','.z5','.z8','.zblorb')]
        canonical = [p for p in candidates if p.stem.casefold() == 'story']
        if len(canonical) == 1:
            candidates = canonical
        if len(candidates) != 1:
            continue
        key = _if_project_command(project.name)
        if key in result:
            continue
        title = 'CraftMaster University' if key == 'craftu' else project.name[6:].replace('-', ' ')
        result[key] = {'title': title, 'file': candidates[0].name,
                       'command': key, 'project': project.name, 'project_root': str(project)}
    return result


def _if_server_catalog(server) -> dict:
    workspace = getattr(server, 'code_workspace', None)
    if workspace is not None:
        return workspace.story_catalog()
    return _if_catalog(getattr(server, 'mutable_builds', None))


def _if_story_path(server, name: str) -> Path:
    item = _if_server_catalog(server).get(name)
    if not item:
        raise FileNotFoundError('IF game unavailable: '+name)
    if item.get('project'):
        root = Path(item['project_root']) / 'Story'
    else:
        from runtime.CinterForgePaths import application_root
        root = application_root() / 'InteractiveFiction/Titles' / name
    path = root / item['file']
    if root.is_symlink() or path.is_symlink() or not path.is_file() or path.stat().st_size > 32*1024*1024:
        raise FileNotFoundError('Install the game first: '+name+' install')
    return path


def _if_installed_catalog(server) -> list[dict]:
    rows = []
    for name, item in _if_server_catalog(server).items():
        try:
            path = _if_story_path(server, name)
        except FileNotFoundError:
            continue
        rows.append({"id": name, "title": item["title"], "format": path.suffix.lstrip("."),
                     "category": "Projects" if item.get("project") else "Installed Titles",
                     "has_autosave": _if_save_path(server, name).is_file()})
    return rows


def _if_story(server, name: str) -> bytes:
    path = _if_story_path(server, name)
    story = path.read_bytes()
    if path.suffix != '.zblorb':
        if story[:1] not in (b'\x03', b'\x05', b'\x08'):
            raise ValueError('Invalid installed Z-code story')
        return story
    # Blorb FORM/IFRS: extract only an embedded ZCOD chunk for the JS VM.
    if len(story) < 12 or story[:4] != b'FORM' or story[8:12] != b'IFRS':
        raise ValueError('Invalid ZBlorb container')
    offset = 12
    while offset + 8 <= len(story):
        kind = story[offset:offset+4]
        length = int.from_bytes(story[offset+4:offset+8], 'big')
        end = offset + 8 + length
        if end > len(story):
            raise ValueError('Malformed ZBlorb chunk length')
        if kind == b'ZCOD':
            content = story[offset+8:end]
            if content[:1] not in (b'\x03',b'\x05',b'\x08'):
                raise ValueError('Unsupported ZBlorb executable')
            return content
        offset = end + (length & 1)
    raise ValueError('ZBlorb has no ZCOD executable')


def _if_save_path(server, name: str, *, screen=None) -> Path:
    if name not in _if_server_catalog(server):
        raise ValueError('Unknown IF title')
    from runtime.CinterForgePaths import application_root
    root = application_root() / 'InteractiveFiction/Saves' / name
    if root.is_symlink() or root.parent.is_symlink():
        raise ValueError('Unsafe IF save location')
    if screen is not None:
        if not isinstance(screen, str) or not re.fullmatch(r'cinter_[0-9a-f]{32}', screen):
            raise ValueError('Invalid in-world story save scope')
        root = root / 'Bedrock' / screen
        if root.is_symlink() or root.parent.is_symlink():
            raise ValueError('Unsafe in-world IF save location')
    return root / 'autosave.conv.json'


def _if_load_save(server, name: str, *, screen=None) -> dict:
    story_hash = hashlib.sha256(_if_story(server, name)).hexdigest()
    path = _if_save_path(server, name, screen=screen)
    if path.is_symlink():
        raise ValueError('Unsafe IF autosave link')
    if not path.is_file():
        return {'found': False, 'story_sha256': story_hash}
    if path.stat().st_size > 2 * 1024 * 1024:
        raise ValueError('IF autosave exceeds size limit')
    saved = json.loads(path.read_text(encoding='utf-8'))
    if (saved.get('schema') != 'cinterforge.conv.if.v1' or
            saved.get('story') != name or saved.get('story_sha256') != story_hash or
            not isinstance(saved.get('vm_state'), dict)):
        raise ValueError('Autosave is incompatible with the installed story')
    return {'found': True, 'story_sha256': story_hash, 'save': saved}


def _if_store_save(server, name: str, saved: dict, *, screen=None) -> None:
    path = _if_save_path(server, name, screen=screen)
    story_hash = hashlib.sha256(_if_story(server, name)).hexdigest()
    if (saved.get('schema') != 'cinterforge.conv.if.v1' or
            saved.get('card_type') != 'CONV' or saved.get('story') != name or
            saved.get('story_sha256') != story_hash or
            not isinstance(saved.get('vm_state'), dict) or
            saved['vm_state'].get('schema') != 'cinterforge.if.quetzal.v1'):
        raise ValueError('Invalid CONV IF autosave or story fingerprint')
    raw = json.dumps(saved, separators=(',', ':'), ensure_ascii=False).encode('utf-8')
    if len(raw) > 2 * 1024 * 1024:
        raise ValueError('IF autosave exceeds size limit')
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_symlink() or path.parent.is_symlink():
        raise ValueError('Unsafe IF autosave target')
    # One previous save survives a torn write or a newer incompatible save.
    candidate = path.with_name('autosave-' + uuid.uuid4().hex + '.tmp')
    with candidate.open('xb') as stream:
        stream.write(raw)
        stream.flush()
        os.fsync(stream.fileno())
    try:
        if path.exists():
            shutil.copyfile(path, path.with_name('autosave.previous.conv.json'))
        os.replace(candidate, path)
    finally:
        candidate.unlink(missing_ok=True)


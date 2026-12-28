"""CinterForgeDevTools — CinterForge Terminal application runtime.

PURPOSE: Optional on-demand DevTools download, verification, receipts, installation and development root selection.
METHODS: _devtools_release, _devtools_builds_pin, _devtools_builds_root, _devtools_destination, _save_devtools_builds_root, _public_manifest, _file_sha256, _devtools_download_partial, _download_public_devtools, _stage_devtools_zip, _verify_native_devtools, install_devtools
STARTUP: Loaded by CinterForgeTerminal.py, the sole staged service entry.
SHUTDOWN: The native owner supervises runtime shutdown. Never execute Setup.
DEPENDENCIES: Standard library and directly imported runtime owners; no host/lifecycle imports.
All function bodies and HTTP/CLI interfaces are retained from the Phase 4 source.
"""
from __future__ import annotations

from runtime.CinterForgePaths import application_root, DEVTOOLS_COMPONENTS, devtools_component
import base64
import hashlib
import ctypes
import errno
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

from runtime import CinterForgeSettings as _CinterForgeSettings


def _devtools_release() -> str:
    from runtime import CinterForgeSettings as _CinterForgeSettings
    import re
    from pathlib import Path
    value = os.environ.get('CINTER_TERMINAL_RELEASE', '')
    if not value:
        # Staged entry point: <Host>/<platform>/<arch>/<release>/webapp/CinterForgeTerminal.py
        value = _CinterForgeSettings.ASSETS.parent.name
    if not re.fullmatch(r'[0-9]{4}\.[0-9]+\.[A-Za-z0-9._-]+', value):
        value = _CinterForgeSettings.CINTERFORGE_TERMINAL_RELEASE
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', value):
        raise RuntimeError('Invalid packaged release identifier')
    return value


def _devtools_builds_pin() -> Path | None:
    """One installed-app Source selection, never a home-cache fallback.

    The developer command uses CINTER_BUILDS_ROOT directly and has no pin.
    Installed Terminal uses one selection file in its native Settings folder.
    No lookup or copying of alternate DevTools/Toolchains installations.
    """
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        return None
    from runtime import CinterForgeSessions as _CinterForgeSessions
    from runtime import CinterForgeSettings as _CinterForgeSettings
    root = _CinterForgeSessions._installed_application_root(_CinterForgeSettings.ASSETS.parent)
    return root / 'Settings/Terminal/devtools-builds.json'


def _devtools_builds_root() -> Path:
    """One explicit location: developer Builds or the installed Source pin.

    No scanning HOME/Source, Documents, Code-OSS workspace, Steam SDKs, or
    packaged application resources. A missing selection means not installed.
    """
    raw = os.environ.get('CINTER_BUILDS_ROOT', '').strip()
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        if not raw:
            raise RuntimeError('Developer CINTER_BUILDS_ROOT is not set')
        root = Path(raw).expanduser()
    elif raw:
        # An explicit process environment override selects exactly one Builds.
        # There is never a search through other installed toolchain locations.
        root = Path(raw).expanduser()
    else:
        pin = _devtools_builds_pin()
        if pin is None or pin.is_symlink() or not pin.is_file():
            raise RuntimeError('No DevTools Source selected: run devtools install <path/to/source>')
        try:
            record = json.loads(pin.read_text(encoding='utf-8'))
            if record.get('schema') != 'cinterforge.devtools-builds.v1':
                raise ValueError('Invalid selection schema')
            root = Path(record['builds'])
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RuntimeError('Invalid DevTools Source selection: ' + str(pin)) from error
    if (not root.is_absolute() or root.name != 'Builds' or root.is_symlink() or
            not root.is_dir()):
        raise RuntimeError('Selected Builds directory is missing or unsafe: ' + str(root))
    root = root.resolve(strict=True)
    if any(part.lower() == 'steamapps' or part.endswith('.app') for part in root.parts):
        raise RuntimeError('DevTools Builds must be outside Steam and app bundles: ' + str(root))
    # Installed apps inherit the selection from their saved user configuration.
    # Export the canonical environment key for the entire runtime (including
    # sessions and managed-VM helpers) after checking the ONE selected root.
    os.environ['CINTER_BUILDS_ROOT'] = str(root)
    return root


def _builds_from_source(source_path: str) -> Path:
    """Explicit, existing Source directory; never silently choose a workspace."""
    source = Path(source_path).expanduser()
    if not source.is_absolute() or not source.is_dir() or source.is_symlink():
        raise ValueError('devtools install requires an existing absolute Source directory')
    source = source.resolve(strict=True)
    if source.name == 'Builds' or any(part.lower() == 'steamapps' or part.endswith('.app')
                                     for part in source.parts):
        raise ValueError('Select the Source directory, outside Steam and application bundles')
    builds = source / 'Builds'
    if builds.is_symlink() or (builds.exists() and not builds.is_dir()):
        raise ValueError('Unsafe existing Builds directory: ' + str(builds))
    if (application_root() / 'Toolchains').is_symlink():
        raise ValueError('Unsafe Toolchains redirect: ' + str(application_root() / 'Toolchains'))
    return builds


def _setup_receipt_verifies_toolchains(builds: Path) -> bool:
    """Recognize Terminal Setup's fully completed shared toolchain closure.

    Setup creates this receipt only after provisioning and verifying its
    dependencies. This is read-only: installed app launch never repairs or
    creates Builds. Runtime also checks its actual required executables.
    """
    receipt = builds / 'Intermediates/CinterForgeTerminal/SetupCache/all.json'
    if receipt.is_symlink() or not receipt.is_file():
        return False
    try:
        record = json.loads(receipt.read_text(encoding='utf-8'))
        if not isinstance(record, dict):
            return False
        required = ('Toolchains/mac', 'Toolchains/WindowsCross',
                    'Toolchains/Windows', 'Toolchains/WebView', 'Toolchains/WebView2')
        outputs = record.get('outputs')
        if (record.get('schema') != 'cinterforge.terminal.setup-dirty.v1' or
                record.get('scope') != 'all' or
                record.get('builds') != str(builds.resolve(strict=True)) or
                not isinstance(outputs, dict)):
            return False
        return all((application_root() / name).is_dir() and not (application_root() / name).is_symlink() and
                   isinstance(outputs.get(name), dict) and
                   isinstance(outputs[name].get('fingerprint'), str) and
                   len(outputs[name]['fingerprint']) == 64 and
                   isinstance(outputs[name].get('files'), int) and
                   outputs[name]['files'] > 0 for name in required)
    except (OSError, ValueError, TypeError, KeyError):
        return False


def _devtools_destination(release: str) -> Path:
    """Small installation receipt; tools themselves go in canonical Builds."""
    root = _devtools_builds_root() / 'Applications/CinterForgeTerminal/DevTools'
    current = root / 'current'
    legacy = root / release
    return legacy if not current.exists() and (legacy / 'stage-receipt.json').is_file() else current


def _save_devtools_builds_root(builds: Path) -> None:
    """Persist the selected destination only after a verified installation."""
    pin = _devtools_builds_pin()
    if pin is None:
        os.environ['CINTER_BUILDS_ROOT'] = str(builds)
        return  # explicit developer source tree; no installed-app preference
    if pin.is_symlink() or (pin.exists() and not pin.is_file()):
        raise RuntimeError('Unsafe DevTools Builds selection file: ' + str(pin))
    pin.parent.mkdir(parents=True, exist_ok=True)
    if pin.parent.is_symlink():
        raise RuntimeError('Unsafe DevTools configuration directory')
    import tempfile
    fd, name = tempfile.mkstemp(prefix='devtools-builds-', suffix='.tmp', dir=pin.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump({'schema': 'cinterforge.devtools-builds.v1',
                       'builds': str(builds)}, stream, indent=2)
            stream.write('\n')
        os.replace(name, pin)
        # A child CLI process cannot mutate its parent's environment. The pin
        # above is therefore the durable handoff for the NEXT app launch.
        # Set this process's CINTER_BUILDS_ROOT too for subsequent commands.
        os.environ['CINTER_BUILDS_ROOT'] = str(builds)
    finally:
        Path(name).unlink(missing_ok=True)


def _devtools_distribution(distribution: str | None = None) -> str:
    """Use the same beta distribution as developer Setup and Install."""
    public = _CinterForgeSettings.PUBLIC_DISTRIBUTION
    base = distribution or os.environ.get('CINTER_DEVTOOLS_DISTRIBUTION') or public + '/beta'
    if base not in (public, public + '/beta'):
        raise ValueError('DevTools requires the approved public Distribution or beta channel')
    return base


def _public_manifest(release: str, *, distribution: str | None = None, component: str = 'mac') -> tuple[dict, str]:
    """Read the public release manifest once; report the actual failure.

    The user has not approved a download at this point: this GET is only a
    small release manifest. It never fetches the multi-GB DevTools archive.
    """
    from runtime import CinterForgeSettings as _CinterForgeSettings
    import re
    from urllib.request import Request, urlopen
    from urllib.error import HTTPError, URLError
    if component not in DEVTOOLS_COMPONENTS:
        raise ValueError('Unknown DevTools component: ' + component)
    target = 'devtools-' + component
    url = f'{_devtools_distribution(distribution)}/{target}-artifacts.json'
    headers = {'Accept': 'application/json', 'Cache-Control': 'no-cache',
               'User-Agent': ('Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) '
                              'AppleWebKit/537.36 (KHTML, like Gecko) '
                              'Chrome/131.0.0.0 Safari/537.36')}
    try:
        with urlopen(Request(url, headers=headers), timeout=40) as stream:
            if getattr(stream, 'status', 200) != 200:
                raise RuntimeError('Public DevTools manifest did not return HTTP 200')
            raw = stream.read(1024 * 1024 + 1)
    except (HTTPError, URLError, TimeoutError, OSError, RuntimeError) as exc:
        raise RuntimeError(f'Public DevTools manifest unavailable at {url}: {exc}') from exc
    if len(raw) > 1024 * 1024:
        raise RuntimeError('Public release manifest is unexpectedly large')
    data = json.loads(raw)
    name = 'CinterForgeTerminal-' + target + '.zip'
    sdk_release = data.get('release')
    if (data.get('schema') != 'cinterforge.terminal.scoped-distribution.v1' or
            data.get('target') != target or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', str(sdk_release or '')) or
            not isinstance(data.get('artifacts'), dict) or
            set(data['artifacts']) != {name} or not isinstance(data['artifacts'][name], dict)):
        raise RuntimeError('Independent DevTools manifest is invalid')
    entry = dict(data['artifacts'][name], filename=name, release=sdk_release, component=component)
    if (not isinstance(entry.get('bytes'), int) or entry['bytes'] <= 0 or
            not re.fullmatch(r'[0-9a-f]{64}', str(entry.get('sha256', '')))):
        raise RuntimeError('Public DevTools release manifest is invalid')
    return entry, url


def _file_sha256(path):
    import hashlib
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for chunk in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def _devtools_download_partial(builds: Path, release: str, filename: str) -> Path:
    """One download location inside selected CinterForge/Toolchains, never OS cache."""
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,127}', filename):
        raise ValueError('Unsafe DevTools download filename')
    return application_root() / 'Toolchains/Downloads' / release / (filename + '.partial')


def _download_public_devtools(url: str, partial, *, length: int, digest: str):
    """Download a verified DevTools ZIP using bounded HTTPS ranges and retries.

    The public archive is several GiB. A single CDN/TLS stream may be severed
    before the transfer completes, so transfer 64 MiB at a time and resume from
    the last fully written byte after a transient disconnect. Preserve an
    incomplete .partial file across sessions; never extract unverified bytes.
    """
    import time
    from http.client import HTTPException
    from urllib.error import HTTPError, URLError
    from urllib.parse import urlsplit
    from urllib.request import Request, urlopen

    if urlsplit(url).scheme != 'https' or urlsplit(url).hostname != 'cinterforge.ucreg.io':
        raise RuntimeError('DevTools must come from the approved public Cloudflare host')
    partial.parent.mkdir(parents=True, exist_ok=True)
    if partial.is_symlink():
        raise RuntimeError('Unsafe DevTools download target')
    current = partial.stat().st_size if partial.is_file() else 0
    if current > length:
        partial.unlink()
        current = 0
    if current == length:
        if _file_sha256(partial) == digest:
            print('[DEVTOOLS] previously downloaded package verified', flush=True)
            return
        partial.unlink()
        current = 0
    if current:
        print(f'[DEVTOOLS] resuming saved download at '
              f'{current / 1073741824:.2f}/{length / 1073741824:.2f} GiB', flush=True)

    window = 64 * 1024 * 1024
    consecutive_failures = 0
    max_failures = 12
    last_report = time.monotonic()
    while current < length:
        requested_end = min(current + window, length) - 1
        headers = {'User-Agent': 'CinterForgeTerminal-devtools/1',
                   'Accept-Encoding': 'identity',
                   'Range': f'bytes={current}-{requested_end}'}
        try:
            with urlopen(Request(url, headers=headers), timeout=90) as source:
                status = getattr(source, 'status', 200)
                if status == 206:
                    match = re.fullmatch(r'bytes (\d+)-(\d+)/(\d+)',
                                         source.headers.get('Content-Range', '').strip())
                    if (not match or int(match[1]) != current or
                            int(match[2]) < current or int(match[2]) > requested_end or
                            int(match[3]) != length):
                        raise RuntimeError('Public DevTools CDN returned an invalid byte range; '
                                           'saved download was not modified')
                    stop = int(match[2]) + 1
                elif status == 200 and current == 0:
                    # A CDN that ignores Range can still deliver one full stream,
                    # but a later disconnect cannot safely resume on that CDN.
                    stop = length
                    print('[DEVTOOLS] CDN ignored Range; streaming full archive', flush=True)
                else:
                    raise RuntimeError(f'Public DevTools CDN did not honor resume '
                                       f'(HTTP {status}); saved download retained')
                with partial.open('ab') as output:
                    while current < stop:
                        block = source.read(min(4 * 1024 * 1024, stop - current))
                        if not block:
                            raise ConnectionError('Remote stream closed before the requested bytes arrived')
                        output.write(block)
                        current += len(block)
                        now = time.monotonic()
                        if now - last_report >= 2 or current == length:
                            print(f'[DEVTOOLS] download {100 * current / length:.1f}% '
                                  f'({current / 1073741824:.2f}/{length / 1073741824:.2f} GiB)',
                                  flush=True)
                            last_report = now
            consecutive_failures = 0
        except HTTPError as error:
            if error.code not in (408, 429, 500, 502, 503, 504):
                raise RuntimeError(f'Public DevTools download HTTP {error.code}; '
                                   f'saved download retained at {partial}') from error
            failure = error
        except (URLError, HTTPException, OSError, TimeoutError) as error:
            # Includes BrokenPipeError, ConnectionResetError and incomplete TLS reads.
            failure = error
        else:
            continue
        # Read failures can happen after writing part of the requested range.
        # Recompute the actual durable offset before starting the next request.
        current = partial.stat().st_size if partial.is_file() else 0
        consecutive_failures += 1
        if consecutive_failures > max_failures:
            raise RuntimeError('Public DevTools download repeatedly disconnected; '
                               f'{current / 1073741824:.2f} GiB retained at {partial}. '
                               'The next approved INSTALL resumes this file.') from failure
        delay = min(2 ** min(consecutive_failures - 1, 4), 16)
        print(f'[DEVTOOLS] connection interrupted ({type(failure).__name__}: {failure}); '
              f'resuming from {current / 1073741824:.2f} GiB in {delay}s '
              f'({consecutive_failures}/{max_failures})', flush=True)
        time.sleep(delay)

    if partial.stat().st_size != length or _file_sha256(partial) != digest:
        # Never stage an archive that differs from the signed-release manifest.
        partial.unlink(missing_ok=True)
        raise RuntimeError('Public DevTools ZIP size/SHA-256 mismatch; invalid partial discarded')
    print('[DEVTOOLS] download 100% — verified published SHA-256', flush=True)


def _stage_devtools_zip(archive_path, destination, release: str, artifact: dict):
    from runtime import CinterForgeSettings as _CinterForgeSettings
    import hashlib
    import os as _os
    from pathlib import Path, PurePosixPath
    import stat
    import tempfile
    import time
    import zipfile
    if destination.is_symlink():
        raise RuntimeError('Unsafe DevTools destination redirect')
    component = artifact['component']
    if component not in DEVTOOLS_COMPONENTS or destination.name != component:
        raise RuntimeError('Invalid DevTools component destination')
    builds = destination.parents[4]
    if builds.name != 'Builds' or builds.is_symlink():
        raise RuntimeError('DevTools must be extracted into the developer Builds directory')
    installed_members = {}
    with zipfile.ZipFile(archive_path) as archive:
        contents = archive.namelist()
        if len(set(contents)) != len(contents) or 'release-manifest.json' not in contents:
            raise RuntimeError('DevTools ZIP has duplicate entries or no manifest')
        meta = json.loads(archive.read('release-manifest.json'))
        files = meta.get('files')
        if (meta.get('schema') != _CinterForgeSettings.FOUR_SCHEMA or meta.get('release') != release or
                meta.get('target') != 'devtools' or meta.get('root') != 'DevTools' or
                not isinstance(files, dict) or set(contents) != set(files) | {'release-manifest.json'}):
            raise RuntimeError('DevTools ZIP member manifest invalid')
        if not files or any(devtools_component(name) != component for name in files):
            raise RuntimeError('DevTools ZIP contains a different component')
        for name, info in files.items():
            parts = PurePosixPath(name).parts
            # README is an authored root-level member of the published ZIP,
            # generated by _devtools_assets. It is not a traversal or SDK path.
            if (not isinstance(info, dict) or
                    (name != 'DevTools/README.txt' and
                     (len(parts) < 4 or parts[:3] != ('DevTools', 'Builds', 'Toolchains'))) or
                    name.startswith('/') or '\\' in name or '..' in parts or '.' in parts or
                    archive.getinfo(name).is_dir() or
                    stat.S_IFMT(archive.getinfo(name).external_attr >> 16) == stat.S_IFLNK or
                    not isinstance(info.get('bytes'), int) or info['bytes'] < 0 or
                    info.get('mode') not in (0o644, 0o755) or
                    ((archive.getinfo(name).external_attr >> 16) & 0o777) != info.get('mode') or
                    not isinstance(info.get('sha256'), str) or len(info['sha256']) != 64 or
                    archive.getinfo(name).file_size != info['bytes'] or
                    '/Servers/Bedrock/' in name):
                raise RuntimeError('Unsafe DevTools ZIP member: ' + name)
        total = sum(x['bytes'] for x in files.values())
        completed = 0
        last = time.monotonic()
        for name, info in files.items():
            # The published ZIP has a portable DevTools/Builds wrapper.
            # Strip it: the real destination is <workspace>/Builds/<source path>.
            parts = PurePosixPath(name).parts
            item = (destination.parent / 'README.txt' if name == 'DevTools/README.txt' else
                    application_root().joinpath(*parts[2:]))
            for parent in [builds, destination, *reversed(list(item.parents)[:-1])]:
                # Every parent in the final destination must remain real.
                if parent.is_symlink():
                    raise RuntimeError('Unsafe DevTools install symlink: ' + str(parent))
            item.parent.mkdir(parents=True, exist_ok=True)
            if item.is_symlink():
                raise RuntimeError('Unsafe DevTools symlink redirect: ' + str(item))
            if item.is_dir():
                # Build-owned file paths can be obstructed by an old directory.
                # Preserve the previous directory; never delete user-authored content.
                import uuid
                backup = destination.parent / 'Previous DevTools Conflicts' / uuid.uuid4().hex / name
                backup.parent.mkdir(parents=True, exist_ok=True)
                item.replace(backup)
            # Avoid rewriting multi-GB unchanged toolchains and invalidating
            # Ninja/Setup incremental-build timestamps on every update.
            if (item.is_file() and not item.is_symlink() and
                    item.stat().st_size == info['bytes'] and
                    _file_sha256(item) == info['sha256']):
                if (item.stat().st_mode & 0o777) != info['mode']:
                    item.chmod(info['mode'])
                installed_members[name] = info['sha256']
                completed += info['bytes']
                continue
            fd, temp_path = tempfile.mkstemp(prefix='Installing-', dir=item.parent)
            _os.close(fd)
            temp = Path(temp_path)
            try:
                h = hashlib.sha256()
                size = 0
                with archive.open(name) as src, temp.open('wb') as dst:
                    for chunk in iter(lambda: src.read(4 * 1024 * 1024), b''):
                        dst.write(chunk)
                        size += len(chunk)
                        h.update(chunk)
                if size != info['bytes'] or h.hexdigest() != info['sha256']:
                    raise RuntimeError('DevTools installed member failed SHA-256: ' + name)
                temp.chmod(info['mode'])
                temp.replace(item)
            finally:
                temp.unlink(missing_ok=True)
            installed_members[name] = info['sha256']
            completed += info['bytes']
            now = time.monotonic()
            if now - last >= 2:
                print(f'[DEVTOOLS] install {100 * completed / total:.1f}% '
                      f'({completed / 1073741824:.2f}/{total / 1073741824:.2f} GiB)', flush=True)
                last = now
    # Do not publish an installation receipt for an SDK whose host-native
    # binaries cannot execute. Runtime readiness must never trust that state.
    if component == 'mac' and platform.system() == 'Darwin':
        from runtime.CinterForgeNodeTools import repair_flattened_launchers
        repair_flattened_launchers(application_root() / 'Toolchains/mac/env', installed_members)
    if ((component == 'mac' and platform.system() == 'Darwin') or
            (component == 'win' and platform.system() == 'Windows')):
        if not _verify_native_devtools(destination):
            raise RuntimeError('DevTools native binary verification failed')
    destination.mkdir(parents=True, exist_ok=True)
    receipt = {'schema': _CinterForgeSettings.FOUR_SCHEMA, 'release': release, 'target': 'devtools',
               'artifact': artifact, 'source': 'public', 'files': installed_members,
               'bedrock': 'excluded-until-app-eula-acceptance'}
    temp_receipt = destination / 'stage-receipt.pending'
    temp_receipt.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
    temp_receipt.replace(destination / 'stage-receipt.json')
    print('[DEVTOOLS] install 100% — all ZIP members verified', flush=True)


def _verify_native_devtools(destination) -> bool:
    """Actually execute local tools where possible; never invent probe success."""
    import platform
    import subprocess
    targets = []
    root = application_root() / 'Toolchains'
    if platform.system() == 'Darwin':
        for name in ('cmake', 'ninja', 'python3', 'node', 'npm', 'npx'):
            targets.append(root / 'mac/env/bin' / name)
    elif platform.system() == 'Windows':
        targets.append(root / 'Windows/MSYS2/usr/bin/bash.exe')
    else:
        for name in ('gcc', 'cmake', 'ninja'):
            candidate = root / 'LinuxSample/bin' / name
            if candidate.is_file():
                targets.append(candidate)
    if not targets:
        print('[DEVTOOLS] No directly runnable host tools in archive; OCI toolchain acceptance requires its native target runner.', flush=True)
        return True
    complete = True
    for exe in targets:
        if not exe.is_file():
            print(f'[DEVTOOLS] version check unavailable: {exe}', flush=True)
            complete = False
            continue
        try:
            env = dict(os.environ)
            if platform.system() == 'Darwin':
                env['PATH'] = str(root / 'mac/env/bin') + os.pathsep + env.get('PATH', '')
            run = subprocess.run([str(exe), '--version'], text=True, capture_output=True,
                                 check=False, timeout=30, env=env)
            if run.returncode:
                raise RuntimeError(run.stderr.strip() or f'exit={run.returncode}')
            print(f'[DEVTOOLS] version check {exe.name}: '
                  f'{(run.stdout or run.stderr).strip().splitlines()[0]}', flush=True)
        except (OSError, RuntimeError, subprocess.TimeoutExpired, IndexError) as error:
            print(f'[DEVTOOLS] version check FAILED {exe}: {error}', flush=True)
            complete = False
    return complete


def _verify_installed_members(builds: Path, destination: Path, record: dict) -> bool:
    """Check every receipt-owned byte, not just a few executable probes.

    A stale receipt must not cause an interrupted update, missing MSYS2 DLL or
    corrupted OCI archive to be advertised as current. This read-only check is
    used only for an explicit install/update command, not at app startup.
    """
    from pathlib import PurePosixPath
    files = record.get('files')
    if not isinstance(files, dict) or not files:
        return False
    for name, expected_sha in files.items():
        parts = PurePosixPath(name).parts
        if name == 'DevTools/README.txt':
            path = (destination.parent if destination.name == 'shared' else destination) / 'README.txt'
        elif (len(parts) >= 4 and parts[:3] == ('DevTools', 'Builds', 'Toolchains') and
              '..' not in parts and '.' not in parts and '\\' not in name):
            path = application_root().joinpath(*parts[2:])
        else:
            return False
        if not isinstance(expected_sha, str) or len(expected_sha) != 64:
            return False
        parent = path.parent
        while parent not in (builds.parent, application_root().parent):
            if parent.is_symlink():
                return False
            if parent == parent.parent:
                return False
            parent = parent.parent
        if not path.is_file() or path.is_symlink():
            return False
        if _file_sha256(path) != expected_sha:
            from runtime.CinterForgeNodeTools import verified_derived_launcher
            if not verified_derived_launcher(application_root() / 'Toolchains/mac/env', name, files):
                return False
    return True


def _activate_selected_devtools() -> None:
    """Apply a new source selection to the native HTTP owner.

    CLI commands run in child processes; their environment changes cannot
    reach an already-running native owner. The durable Builds pin is read on
    restart, where CINTER_BUILDS_ROOT is exported before guest startup.
    """
    from runtime import CinterForgeCommands as commands
    try:
        commands._api('/api/lifecycle/reboot', body={'component': 'app'})
    except (OSError, RuntimeError, ValueError) as error:
        print('[DEVTOOLS] Source selected; relaunch Terminal to activate: ' +
              str(error), flush=True)


# Server-owned RuntimeEnv; separate from CinterEnv and DevTools.
# Producer Build and consumer Setup share the same canonical owner archive.
# Installed applications can acquire published releases independently.
_SERVER_DISTRIBUTION = 'https://cinterforge.ucreg.io/CinterForgeServer/Distribution/beta/Environments'


def _server_environment_target(target: str | None = None) -> tuple[str, str]:
    if target is not None:
        if target not in ('mac', 'linux', 'win'):
            raise ValueError('Invalid RuntimeEnv platform: ' + target)
        return target, 'arm64' if target == 'mac' else 'x64'
    system = {'Darwin': 'mac', 'Linux': 'linux', 'Windows': 'win'}.get(platform.system())
    arch = {'arm64': 'arm64', 'aarch64': 'arm64', 'x86_64': 'x64', 'amd64': 'x64'}.get(platform.machine().lower())
    if (system, arch) not in (('mac', 'arm64'), ('linux', 'x64'), ('win', 'x64')):
        raise RuntimeError('No published CinterForge Server RuntimeEnv for this platform')
    return system, arch


def _server_environment_root(builds: Path, target: str | None = None) -> Path:
    system, arch = _server_environment_target(target)
    # Setup/Build owns the developer environment; Stage and native runtime
    # share the independent installed closure. Neither is inside Terminal.
    parent = (builds / 'Applications/CinterForgeServer/Installed'
              if builds.name == 'Builds' else builds / 'Applications/Runtime')
    root = parent / system / arch / 'RuntimeEnv'
    for path in (root, *root.parents):
        if path.is_symlink():
            raise RuntimeError('Unsafe Server environment path: ' + str(path))
        if path == builds:
            break
    return root


def runtime_python_environment(env=None):
    """Match Server's relocated interpreter isolation for application consumers."""
    clean = dict(os.environ if env is None else env)
    for key in tuple(clean):
        if (key.startswith(('PYTHON', 'DYLD_')) or key in
                ('VIRTUAL_ENV', '__PYVENV_LAUNCHER__', 'LD_LIBRARY_PATH', 'LD_PRELOAD', 'LD_AUDIT')):
            clean.pop(key, None)
    clean.update(PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
    return clean


def _server_environment_manifest(target: str | None = None) -> dict:
    system, arch = _server_environment_target(target)
    url = f'{_SERVER_DISTRIBUTION}/{system}/{arch}/manifest.json'
    with urlopen(Request(url, headers={'Accept': 'application/json', 'Cache-Control': 'no-cache',
                                       'User-Agent': 'CinterForgeTerminal-devtools/1'}), timeout=40) as response:
        raw = response.read(8 * 1024 * 1024 + 1)
    if len(raw) > 8 * 1024 * 1024:
        raise RuntimeError('Server environment manifest too large')
    doc = json.loads(raw)
    if not isinstance(doc, dict) or not isinstance(doc.get('artifacts'), dict):
        raise RuntimeError('Invalid published Server environment manifest')
    entry = doc['artifacts'].get('RuntimeEnv')
    if not isinstance(entry, dict):
        raise RuntimeError('Published Server manifest does not contain RuntimeEnv')
    digest = entry.get('sha256')
    version = doc.get('version')
    prefix = f'CinterForgeServer/Distribution/beta/Environments/{system}/{arch}'
    if (doc.get('schema') != 'cinterforge.python-environment.distribution.v1' or
            doc.get('channel') != 'beta' or doc.get('platform') != system or doc.get('arch') != arch or
            doc.get('scope') != 'tested Python environments; not standalone Endstone' or
            not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', str(version or '')) or
            not re.fullmatch(r'[0-9a-f]{64}', str(digest or '')) or
            type(entry.get('bytes')) is not int or entry['bytes'] <= 0 or
            entry.get('key') != f'{prefix}/{digest}/RuntimeEnv.zip'):
        raise RuntimeError('Invalid published Server RuntimeEnv manifest')
    test = entry.get('test', {})
    expected = {'schema': 'cinterforge.python-environment.test.v1', 'result': 'pass',
                'profile': 'RuntimeEnv', 'platform': system, 'arch': arch, 'version': version,
                'archive_sha256': digest, 'bytes': entry['bytes'],
                'scope': 'relocated environment execution', 'standalone_endstone_accepted': False}
    if (not isinstance(test, dict) or any(test.get(k) != v for k, v in expected.items()) or
            not isinstance(test.get('native_status'), dict) or
            not isinstance(test['native_status'].get('limitations'), list) or
            not isinstance(test.get('passed_probes'), list) or not test['passed_probes']):
        raise RuntimeError('Server RuntimeEnv has no matching published Test receipt')
    return dict(entry, version=version, platform=system, arch=arch, origin='published-beta',
                url='https://cinterforge.ucreg.io/' + entry['key'])


def _server_environment_files(manifest: dict, artifact: dict) -> dict:
    from pathlib import PurePosixPath
    if not isinstance(manifest, dict):
        raise RuntimeError('Invalid Server environment archive manifest')
    inputs = manifest.get('inputs', {})
    files = manifest.get('files')
    if (manifest.get('schema') != 'cinterforge.python-environment.candidate.v1' or
            manifest.get('profile') != 'RuntimeEnv' or manifest.get('version') != artifact['version'] or
            not isinstance(inputs, dict) or inputs.get('platform') != artifact['platform'] or inputs.get('arch') != artifact['arch'] or
            not isinstance(files, dict) or not files):
        raise RuntimeError('Server environment archive manifest mismatch')
    names = set()
    for name, info in files.items():
        parts = PurePosixPath(name).parts
        if (not name.startswith('python/') or len(parts) < 2 or
                '/'.join(parts) != name or '..' in parts or '\\' in name or ':' in name or
                not isinstance(info, dict) or type(info.get('size')) is not int or info['size'] < 0 or
                type(info.get('mode')) is not int or not 0 <= info['mode'] <= 0o777 or
                not re.fullmatch(r'[0-9a-f]{64}', str(info.get('sha256', '')))):
            raise RuntimeError('Unsafe Server environment member: ' + name)
        key = name.casefold() if artifact['platform'] in ('mac', 'win') else name
        if key in names:
            raise RuntimeError('Server environment filename collision: ' + name)
        names.add(key)
    if any(any(str(parent) in names for parent in PurePosixPath(name).parents) for name in names):
        raise RuntimeError('Server environment file/directory collision')
    executable = 'python/python.exe' if artifact['platform'] == 'win' else 'python/bin/cinter-python'
    if executable not in files:
        raise RuntimeError('Server environment has no native launcher: ' + executable)
    return files


def _server_environment_receipt(root: Path) -> dict | None:
    path = root / 'terminal-install.json'
    if path.is_symlink() or not path.is_file():
        return None
    data = json.loads(path.read_text(encoding='utf-8'))
    if not isinstance(data, dict) or data.get('schema') != 'cinterforge.terminal.server-environment.v1':
        raise RuntimeError('Invalid Server environment installation receipt')
    return data


def _server_environment_problem(root: Path, receipt: dict) -> str | None:
    """Verify every payload file; tolerate only unlisted macOS Finder metadata."""
    try:
        manifest_path = root / 'manifest.json'
        if manifest_path.is_symlink() or _file_sha256(manifest_path) != receipt['manifest_sha256']:
            return 'manifest checksum mismatch'
        files = _server_environment_files(json.loads(manifest_path.read_text('utf-8')), receipt['artifact'])
        actual = set()
        for item in root.rglob('*'):
            rel = item.relative_to(root).as_posix()
            if item.is_symlink():
                return 'unexpected symbolic link: ' + rel
            if item.is_file():
                # Finder can write metadata even during installation. It is
                # not a RuntimeEnv payload member. Listed files remain strict.
                if (receipt['artifact']['platform'] == 'mac' and
                        item.name == '.DS_Store' and rel not in files):
                    continue
                actual.add(rel)
            elif not item.is_dir():
                return 'unexpected filesystem entry: ' + rel
        expected = set(files) | {'manifest.json', 'terminal-install.json'}
        if actual != expected:
            return f'inventory mismatch (missing={sorted(expected - actual)[:5]}, extra={sorted(actual - expected)[:5]})'
        for name, info in files.items():
            member = root / name
            st = member.stat()
            if st.st_size != info['size']:
                return 'size mismatch: ' + name
            if os.name != 'nt' and stat.S_IMODE(st.st_mode) != info['mode']:
                return f'mode mismatch: {name} ({stat.S_IMODE(st.st_mode):o} != {info["mode"]:o})'
            if _file_sha256(member) != info['sha256']:
                return 'SHA-256 mismatch: ' + name
        return None
    except (OSError, ValueError, KeyError, TypeError, RuntimeError) as exc:
        return str(exc)


def _verify_server_environment(root: Path, receipt: dict) -> bool:
    return _server_environment_problem(root, receipt) is None


def _existing_server_environment_problem(root: Path) -> str | None:
    if not root.exists():
        return None
    try:
        receipt = _server_environment_receipt(root)
        return _server_environment_problem(root, receipt) if receipt else 'missing installation receipt'
    except (OSError, ValueError, TypeError, RuntimeError) as exc:
        return str(exc)


def _cleanup_server_environment_tree(root: Path) -> None:
    """Dispose of a retired generated tree without invalidating an active install."""
    for attempt in range(4):
        try:
            shutil.rmtree(root)
            return
        except OSError as exc:
            if not root.exists() and not root.is_symlink():
                return
            # Finder can create .DS_Store between enumeration and rmdir.
            if exc.errno in (errno.ENOTEMPTY, errno.EEXIST, errno.ENOENT) and attempt < 3:
                time.sleep(0.15 * (attempt + 1))
                continue
            print(f'[RUNTIMEENV] Cleanup incomplete; generated remainder retained at {root}: {exc}',
                  flush=True)
            return


@contextmanager
def _server_environment_workspace(parent: Path, prefix: str):
    # Unlike TemporaryDirectory, this does not let a cleanup race mask the
    # actual installation result or a primary extraction/verification error.
    work = Path(tempfile.mkdtemp(prefix=prefix, dir=parent))
    try:
        yield work
    finally:
        _cleanup_server_environment_tree(work)


def _replace_server_environment(candidate: Path, root: Path, receipt: dict) -> None:
    """Publish a verified generated installation, retaining any damaged old tree."""
    problem = _server_environment_problem(candidate, receipt)
    if problem is not None:
        raise RuntimeError('New RuntimeEnv verification failed: ' + problem)
    previous_problem = _existing_server_environment_problem(root)
    old = root.with_name(root.name + ('-retained-' if previous_problem is not None else '-previous-') + uuid.uuid4().hex)
    if root.exists():
        if root.is_symlink() or not root.is_dir():
            raise RuntimeError('Unsafe existing RuntimeEnv path: ' + str(root))
        if previous_problem is not None:
            print('[RUNTIMEENV] Repairing generated installation: ' + previous_problem, flush=True)
        root.replace(old)
    try:
        candidate.replace(root)
    except OSError:
        if old.exists():
            old.replace(root)
        raise
    if old.exists():
        if previous_problem is not None:
            print('[RUNTIMEENV] Previous unverified installation retained at: ' + str(old), flush=True)
        else:
            _cleanup_server_environment_tree(old)


def _stage_server_environment(archive_path: Path, root: Path, artifact: dict, *, probe: bool = True) -> None:
    # All members are authenticated by the owner's content-addressed archive
    # and inner inventory. No executable or source is installed from elsewhere.
    if archive_path.stat().st_size != artifact['bytes'] or _file_sha256(archive_path) != artifact['sha256']:
        raise RuntimeError('Server archive SHA-256 mismatch')
    root.parent.mkdir(parents=True, exist_ok=True)
    with _server_environment_workspace(root.parent, 'ServerInstall-') as temp:
        stage = temp / 'new'
        stage.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            names = archive.namelist()
            if len(names) != len(set(names)) or 'manifest.json' not in names:
                raise RuntimeError('Server ZIP has duplicate or missing manifest')
            raw = archive.read('manifest.json')
            files = _server_environment_files(json.loads(raw), artifact)
            if set(names) != set(files) | {'manifest.json'}:
                raise RuntimeError('Server ZIP inventory mismatch')
            for name, info in files.items():
                member = archive.getinfo(name)
                if (member.is_dir() or stat.S_IFMT(member.external_attr >> 16) != stat.S_IFREG or
                        member.file_size != info['size'] or (member.external_attr >> 16) & 0o777 != info['mode']):
                    raise RuntimeError('Invalid Server ZIP member: ' + name)
            total, completed, last = sum(info['size'] for info in files.values()), 0, time.monotonic()
            for name, info in files.items():
                target = stage / name
                target.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(name) as src, target.open('xb') as dst:
                    shutil.copyfileobj(src, dst, length=4 * 1024 * 1024)
                if _file_sha256(target) != info['sha256']:
                    raise RuntimeError('Server member SHA-256 mismatch: ' + name)
                target.chmod(info['mode'])
                completed += info['size']
                now = time.monotonic()
                if now - last >= 2 or completed == total:
                    print(f'[RUNTIMEENV] Install {100 * completed / max(total, 1):.1f}%', flush=True)
                    last = now
            (stage / 'manifest.json').write_bytes(raw)
        receipt = {'schema': 'cinterforge.terminal.server-environment.v1', 'artifact': artifact,
                   'manifest_sha256': hashlib.sha256(raw).hexdigest()}
        (stage / 'terminal-install.json').write_text(json.dumps(receipt, indent=2) + '\n', encoding='utf-8')
        launcher = stage / ('python/python.exe' if artifact['platform'] == 'win' else 'python/bin/cinter-python')
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1')
        if probe:
            subprocess.run([str(launcher), '-B', '-c', 'import sys; print(sys.version)'],
                           cwd=stage, env=env, stdin=subprocess.DEVNULL, check=True, timeout=60)
        _replace_server_environment(stage, root, receipt)
    print('[RUNTIMEENV] Installed: ' + str(root), flush=True)


def _server_environment_current(builds: Path, artifact: dict) -> bool:
    root = _server_environment_root(builds, artifact['platform'])
    try:
        receipt = _server_environment_receipt(root)
        return bool(receipt and all(receipt.get('artifact', {}).get(k) == artifact.get(k)
                                    for k in ('sha256', 'bytes', 'version', 'platform', 'arch')) and
                    _verify_server_environment(root, receipt))
    except (OSError, ValueError, TypeError, RuntimeError):
        return False


def _install_server_environment(builds: Path, artifact: dict) -> None:
    root = _server_environment_root(builds)
    if _server_environment_current(builds, artifact):
        print('[RUNTIMEENV] Current', flush=True)
        return
    # A maintainer may already have the exact owner archive from Server Build.
    # Reuse it without modifying its producer-owned file or receipt.
    owner_archive = (builds / 'Applications/CinterForgeServer' / 'Environments' / artifact['platform'] /
                     artifact['arch'] / 'RuntimeEnv.zip')
    if (owner_archive.is_file() and
            not any(path.is_symlink() for path in (owner_archive, *owner_archive.parents)) and
            owner_archive.stat().st_size == artifact['bytes'] and
            _file_sha256(owner_archive) == artifact['sha256']):
        print('[DEVTOOLS] Reusing verified Server owner archive: ' + str(owner_archive), flush=True)
        _stage_server_environment(owner_archive, root, artifact)
        return
    partial = root.parent / ('RuntimeEnv-' + artifact['sha256'] + '.zip.partial')
    print('[DEVTOOLS] Downloading independently published Server RuntimeEnv', flush=True)
    _download_public_devtools(artifact['url'], partial, length=artifact['bytes'], digest=artifact['sha256'])
    _stage_server_environment(partial, root, artifact)
    partial.unlink(missing_ok=True)


def _code_environment_state() -> Path:
    """Use the runtime owner's existing writable root, not the DevTools Source pin."""
    raw = os.environ.get('CINTER_TERMINAL_WRITABLE_ROOT', '')
    root = Path(raw)
    if not raw or not root.is_absolute() or not root.is_dir() or any(p.is_symlink() for p in (root, *root.parents)):
        raise RuntimeError('RuntimeEnv requires an active local Terminal session')
    return root.resolve(strict=True)


def code_environment(operation: str) -> int:
    """Manage the native RuntimeEnv independently of cross-platform DevTools."""
    state = _code_environment_state()
    root = _server_environment_root(state)
    if operation == 'status':
        receipt = _server_environment_receipt(root)
        if receipt and _verify_server_environment(root, receipt):
            print('RuntimeEnv: ' + str(receipt['artifact']['version']))
            print('Location: ' + str(root))
            print('Inform toolchain: ' + ('present; native execution checked during Test' if (root / 'python/iftoolchain/Tools/Inform7').is_dir() else 'missing; use code update'))
        else:
            print('RuntimeEnv: not installed or verification failed; use code install')
        return 0
    if operation == 'uninstall':
        receipt = _server_environment_receipt(root)
        if not receipt or not _verify_server_environment(root, receipt):
            raise RuntimeError('No verified managed RuntimeEnv to uninstall; existing files preserved')
        print('Remove RuntimeEnv only: ' + str(root), flush=True)
        if input('Type UNINSTALL to confirm: ').strip() != 'UNINSTALL':
            return 1
        shutil.rmtree(root)
        return 0
    if operation not in ('install', 'update'):
        raise ValueError('Unknown RuntimeEnv operation')
    if operation == 'install':
        receipt = _server_environment_receipt(root)
        if receipt and _verify_server_environment(root, receipt):
            _runtime_if_resources(root, state, 'setup')
            print('RuntimeEnv is already installed: ' + str(root), flush=True)
            return 0
    local = _cached_runtime_candidate(state) if state.name == 'Builds' else None
    artifact = local[1] if local else _server_environment_manifest()
    if _server_environment_current(state, artifact):
        _runtime_if_resources(root, state, 'setup')
        print('RuntimeEnv is current: ' + str(root), flush=True)
        return 0
    print('Install native RuntimeEnv (no DevTools or guest VM):', flush=True)
    print('  Location: ' + str(root), flush=True)
    print(f'  Maximum transfer: {artifact["bytes"] / 1073741824:.2f} GiB', flush=True)
    if input('Type INSTALL to confirm: ').strip() != 'INSTALL':
        print('Canceled; no files changed', flush=True)
        return 1
    if local:
        _stage_server_environment(local[0], root, artifact)
    else:
        _install_server_environment(state, artifact)
    _runtime_if_resources(root, state, 'setup')
    return 0



def _runtime_if_resources(root: Path, storage: Path, operation: str, source: Path | None = None) -> None:
    """Use Server's portable resource installer; no foreign executable required."""
    bundle = root / 'python/iftoolchain'
    server = bundle / 'CinterForgeServer'
    receipt = _server_environment_receipt(root)
    if not receipt or not _verify_server_environment(root, receipt):
        raise RuntimeError('Verified RuntimeEnv required for IF Resources')
    if not (bundle / 'ThirdPartyWebTools').is_dir():
        raise RuntimeError('RuntimeEnv lacks Server-owned IF Resources; build/publish the current owner archive')
    env = dict(os.environ, PYTHONPATH=str(server), PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
               CINTERFORGE_IF_TOOLCHAIN_ROOT=str(bundle), CINTERFORGE_STORAGE_ROOT=str(storage.resolve()))
    env.pop('PYTHONHOME', None)
    env.pop('CINTERFORGE_INSTALL_STORAGE_ROOT', None)
    code = ('from pathlib import Path; import sys; '
            'from cf.build_cinterforge.runtime.third_party_web_tools import sync_retained_archives; '
            'sync_retained_archives(Path(sys.argv[1]), Path(sys.argv[2]), operation=sys.argv[3], '
            'source_storage=Path(sys.argv[4]) if sys.argv[4] else None)')
    subprocess.run([sys.executable, '-B', '-c', code, str(server.parent), str(bundle/'ThirdPartyWebTools'),
                    operation, str(source) if source else ''], cwd=server, env=env, check=True)


def runtime_if_context(root: Path, storage: Path) -> tuple[Path, Path, dict]:
    """Resolve staged native tools and, in development, current Server code."""
    receipt = _server_environment_receipt(root)
    if not receipt or not _verify_server_environment(root, receipt):
        raise RuntimeError('Verified native RuntimeEnv required; run code install or code update')
    system, arch = _server_environment_target()
    if (receipt['artifact']['platform'], receipt['artifact']['arch']) != (system, arch):
        raise RuntimeError('RuntimeEnv is not native to this Terminal host')
    bundle = root / 'python/iftoolchain'
    server = bundle / 'CinterForgeServer'
    browser = server / 'cf/ifserver/resources/Code'
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        builds = os.environ.get('CINTER_BUILDS_ROOT')
        if not builds:
            raise RuntimeError('Development RuntimeEnv requires CINTER_BUILDS_ROOT')
        builds = Path(builds).expanduser()
        if (not builds.is_absolute() or builds.name != 'Builds' or builds.is_symlink()
                or builds.resolve() != storage.resolve()):
            raise RuntimeError('Development RuntimeEnv storage must be the shared Builds directory')
        server = builds.resolve().parent / 'CinterForgeServer'
    tools = bundle / 'Tools'
    home = tools / 'Inform7'
    launcher = root / ('python/python.exe' if system == 'win' else 'python/bin/cinter-python')
    suffix = '.exe' if system == 'win' else ''
    def executable(folder, names):
        for name in names:
            for candidate in sorted(folder.rglob(name + suffix)):
                if candidate.is_file() and (system == 'win' or os.access(candidate, os.X_OK)):
                    return candidate
        raise RuntimeError('RuntimeEnv is missing ' + '/'.join(names) + '; update the Server-owned RuntimeEnv')
    if not (server / 'cf/ifserver/maintenance/story_build.py').is_file() or not any(p.is_dir() for p in home.rglob('Internal')):
        raise RuntimeError('RuntimeEnv has no headless Inform toolchain; run code update')
    executable(home, ('inform7', 'ni'))
    executable(home, ('inform6',))  # Matched backend for Inform 7 only.
    compiler_platform = {'mac': 'macos-arm64', 'win': 'windows-x64', 'linux': 'linux-x64'}[system]
    inform6 = tools / 'Inform' / compiler_platform / ('inform6' + suffix)
    compiler_receipt = tools / 'Inform/inform.json'
    compiler_records = json.loads(compiler_receipt.read_text()).get('tools', []) if compiler_receipt.is_file() else []
    if (not inform6.is_file() or (system != 'win' and not os.access(inform6, os.X_OK)) or
            not any(entry.get('kind') == 'inform6' and
                    entry.get('file') == inform6.relative_to(tools/'Inform').as_posix() and
                    re.search(r'(?<![\d.])6\.44(?![\d.])', entry.get('probe', '')) and
                    entry.get('probe_returncode') == 0 for entry in compiler_records)):
        raise RuntimeError('RuntimeEnv is missing standalone Inform 6.44; update the Server-owned RuntimeEnv')
    executable(home, ('inblorb', 'cBlorb'))
    dot = executable(tools / 'bin', ('dot',))
    env = dict(os.environ)
    for key in ('PYTHONHOME', 'CINTERFORGE_INSTALL_STORAGE_ROOT', 'CINTERFORGE_IF_IMMUTABLE_GRAPH_ROOT',
                'CINTERFORGE_INFORM7_COMPILE', 'CINTERFORGE_INF7', 'CINTERFORGE_IF_BUILD_PROJECT'):
        env.pop(key, None)
    env.update(PYTHONPATH=str(server), PYTHONDONTWRITEBYTECODE='1', PYTHONNOUSERSITE='1',
               CINTERFORGE_IF_TOOLCHAIN_ROOT=str(bundle), CINTERFORGE_STORAGE_ROOT=str(storage.resolve()),
               CINTERFORGE_IF_BROWSER_CODE_ROOT=str(browser),
               CINTERFORGE_IF_RUNTIME_ROOT=str(tools), CINTERFORGE_INFORM_HOME=str(home),
               CINTERFORGE_INFORM6=str(inform6), CINTERFORGE_GRAPHVIZ_DOT=str(dot),
               CINTERFORGE_IF_ZMACHINE_BACKEND='javascript', CINTERFORGE_UPDATE_DATA_PIPELINE='1',
               CINTERFORGE_IF_OFFLINE='1', PLAYWRIGHT_BROWSERS_PATH=str(storage/'InteractiveFiction/Intermediates/Playwright'))
    # Native tools may have colocated shared libraries or helper executables.
    env['PATH'] = os.pathsep.join([str(tools/'bin'), str(inform6.parent), env.get('PATH', '')])
    return launcher, server, env


def _runtime_owner_archive(builds: Path, target: str | None = None) -> Path:
    system, arch = _server_environment_target(target)
    path = builds / 'Applications/CinterForgeServer' / 'Environments' / system / arch / 'RuntimeEnv.zip'
    if any(p.is_symlink() for p in (path, *path.parents)):
        raise RuntimeError('Unsafe RuntimeEnv owner archive: ' + str(path))
    return path


def _cached_runtime_candidate(builds: Path, target: str | None = None):
    """A single owner cache; content identity, never checkout or origin identity."""
    archive = _runtime_owner_archive(builds, target)
    if not archive.exists():
        if (builds.parent / 'CinterForgeServer').is_dir():
            raise RuntimeError(f'Missing local Server RuntimeEnv; run Server ./Cinter all {target}')
        return None
    if not archive.is_file():
        raise RuntimeError('Invalid RuntimeEnv owner archive: ' + str(archive))
    system, arch = _server_environment_target(target)
    with zipfile.ZipFile(archive) as payload:
        manifest = json.loads(payload.read('manifest.json'))
        version = manifest.get('version')
        if not isinstance(version, str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,63}', version):
            raise RuntimeError('Invalid RuntimeEnv version')
        artifact = {'version': version, 'platform': system, 'arch': arch,
                    'sha256': _file_sha256(archive), 'bytes': archive.stat().st_size}
        files = _server_environment_files(manifest, artifact)
        names = payload.namelist()
        if len(names) != len(set(names)) or set(names) != set(files) | {'manifest.json'}:
            raise RuntimeError('RuntimeEnv owner archive inventory mismatch')
    if (builds.parent / 'CinterForgeServer').is_dir():
        staged = builds / 'Applications/CinterForgeServer' / 'Staged' / version / 'Environments' / system / arch / 'RuntimeEnv.zip'
        test_path = staged.with_suffix('.test.json')
        local_dev = system == 'mac' and os.environ.get('CINTERFORGE_LOCAL_DEV') == '1'
        required = (staged,) if local_dev else (staged, test_path)
        if not all(p.is_file() and not any(q.is_symlink() for q in (p, *p.parents)) for p in required):
            raise RuntimeError(f'Local Server RuntimeEnv not staged/tested; run Server ./Cinter all {target}')
        test = {} if local_dev else json.loads(test_path.read_text('utf-8'))
        expected = {'schema': 'cinterforge.python-environment.test.v1', 'version': version,
                    'platform': system, 'arch': arch, 'profile': 'RuntimeEnv', 'result': 'pass',
                    'archive_sha256': artifact['sha256'], 'bytes': artifact['bytes']}
        if ((not local_dev and (not isinstance(test, dict) or any(test.get(k) != v for k,v in expected.items()))) or staged.stat().st_size != artifact['bytes']
                or _file_sha256(staged) != artifact['sha256']):
            raise RuntimeError(f'Local Server RuntimeEnv Build/Stage/Test mismatch; run Server ./Cinter all {target}')
    return archive, artifact


def prepare_local_runtimeenv(builds: Path, target: str) -> None:
    """Use Server's existing dependency producer; only invoked by Setup/Run."""
    owner = builds.parent / 'CinterForgeServer'
    producer = owner / 'cf/build_cinterforge/runtime/developer_runtime_bundle.py'
    if not producer.is_file() or any(p.is_symlink() for p in (producer, *producer.parents)):
        raise RuntimeError('Missing or linked local Server RuntimeEnv producer: ' + str(producer))
    subprocess.run([sys.executable, '-B', '-c',
                    'import runpy, sys; runpy.run_path(sys.argv[1])["prepare_runtimeenv"](sys.argv[2])',
                    str(producer), target], cwd=owner,
                   env=dict(os.environ, CINTER_BUILDS_ROOT=str(builds), PYTHONPATH=str(owner)), check=True)


def prepare_runtime_environment(builds: Path, target: str) -> None:
    """Ordinary Terminal Setup: use owner bytes already in Builds, or acquire them."""
    try:
        cached = _cached_runtime_candidate(builds, target)
    except (FileNotFoundError, ValueError, KeyError, TypeError, RuntimeError, zipfile.BadZipFile) as exc:
        owner = builds.parent / 'CinterForgeServer'
        # The native Full dev Build already owns Build/Stage preparation and
        # deliberately does not require release acceptance. Do not run Test
        # from this Build's materialization step.
        if not owner.is_dir() or os.environ.get('CINTERFORGE_LOCAL_DEV') == '1':
            raise
        _runtime_owner_archive(builds, target)  # reject unsafe paths before preparation
        print(f'[RuntimeEnv Setup] Reconciling local owner dependency: {exc}', flush=True)
        prepare_local_runtimeenv(builds, target)
        cached = _cached_runtime_candidate(builds, target)
    if cached is None:
        archive = _runtime_owner_archive(builds, target)
        artifact = _server_environment_manifest(target)
        partial = archive.with_name('RuntimeEnv-' + artifact['sha256'] + '.zip.partial')
        _download_public_devtools(artifact['url'], partial, length=artifact['bytes'], digest=artifact['sha256'])
        if partial.stat().st_size != artifact['bytes'] or _file_sha256(partial) != artifact['sha256']:
            raise RuntimeError('Downloaded RuntimeEnv archive verification failed')
        if not archive.exists():
            partial.replace(archive)
        else:
            partial.unlink()
        cached = _cached_runtime_candidate(builds, target)
    archive, artifact = cached
    root = _server_environment_root(builds, target)
    if not _server_environment_current(builds, artifact):
        _stage_server_environment(archive, root, artifact, probe=False)
    # The platform-neutral browser resource archives are already authenticated
    # by the Server-owned RuntimeEnv inventory. Setup alone materializes them.
    _runtime_if_resources(root, builds, 'setup')
    print('[RuntimeEnv Setup] Ready: ' + str(archive), flush=True)


def build_runtime_environment(builds: Path, target: str) -> None:
    """Ordinary Terminal Build consumes the latest cache bytes, entirely offline."""
    cached = _cached_runtime_candidate(builds, target)
    if cached is None:
        raise RuntimeError(f'RuntimeEnv missing; run ./Cinter setup {target}')
    archive, artifact = cached
    root = _server_environment_root(builds, target)
    if not _server_environment_current(builds, artifact):
        raise RuntimeError(f'RuntimeEnv Setup is incomplete or changed; run ./Cinter setup {target}')
    _runtime_if_resources(root, builds, 'verify')
    print('[RuntimeEnv Build] Ready: ' + str(root), flush=True)


def stage_runtime_environment(builds: Path, installed_state: Path, target: str, *, verify_only: bool = False) -> Path:
    """Ordinary Terminal Stage copies verified unpacked Build bytes; never downloads or unzips."""
    source = _server_environment_root(builds, target)
    receipt = _server_environment_receipt(source)
    if not receipt or not _verify_server_environment(source, receipt):
        raise RuntimeError(f'RuntimeEnv Build missing or invalid; run ./Cinter build {target}')
    artifact = receipt['artifact']
    cached = _cached_runtime_candidate(builds, target)
    if cached is None or any(cached[1].get(k) != artifact.get(k) for k in ('sha256', 'bytes', 'version', 'platform', 'arch')):
        raise RuntimeError(f'RuntimeEnv owner archive changed; run Terminal ./Cinter all {target}')
    system, arch = _server_environment_target(target)
    if (artifact.get('platform'), artifact.get('arch')) != (system, arch):
        raise RuntimeError('RuntimeEnv Build has the wrong platform')
    root = _server_environment_root(installed_state, target)
    if _server_environment_current(installed_state, artifact):
        _runtime_if_resources(root, installed_state, 'verify' if verify_only else 'stage', builds)
        print('[RuntimeEnv Stage] Current: ' + str(root), flush=True)
        return root
    if verify_only:
        raise RuntimeError(f'RuntimeEnv Stage missing or stale; run ./Cinter stage {target}')
    root.parent.mkdir(parents=True, exist_ok=True)
    with _server_environment_workspace(root.parent, 'RuntimeEnvStage-') as work:
        candidate = work / 'new'
        shutil.copytree(source, candidate, copy_function=shutil.copy2)
        _replace_server_environment(candidate, root, receipt)
    _runtime_if_resources(root, installed_state, 'stage', builds)
    print('[RuntimeEnv Stage] Installed: ' + str(root), flush=True)
    return root


def _install_devtools_components(builds: Path, *, component: str = 'all',
                                 distribution: str | None = None, confirm: bool = True) -> int:
    """Use the existing downloader/extractor once per selected ZIP."""
    if component not in (*DEVTOOLS_COMPONENTS, 'all'):
        raise ValueError('Unknown DevTools component: ' + component)
    selected = DEVTOOLS_COMPONENTS if component == 'all' else (component,)
    release = _devtools_release()
    destination = builds / 'Applications/CinterForgeTerminal/DevTools/current'
    base = _devtools_distribution(distribution)
    artifacts = [_public_manifest(release, distribution=base, component=name)[0]
                 for name in selected]
    if confirm:
        for artifact in artifacts:
            print(f'[DEVTOOLS] {artifact["component"]}: {artifact["bytes"] / 1073741824:.2f} GiB', flush=True)
        if input('Type INSTALL to confirm: ').strip() != 'INSTALL':
            print('[DEVTOOLS] canceled; no files changed', flush=True)
            return 1
    for artifact in artifacts:
        name = artifact['component']
        root = destination / name
        receipt = root / 'stage-receipt.json'
        if receipt.is_file() and not receipt.is_symlink():
            record = json.loads(receipt.read_text())
            if (record.get('artifact') == artifact and
                    _verify_installed_members(builds, root, record)):
                if name == 'mac' and platform.system() == 'Darwin':
                    from runtime.CinterForgeNodeTools import repair_flattened_launchers
                    repair_flattened_launchers(application_root() / 'Toolchains/mac/env', record['files'])
                    if not _verify_native_devtools(root):
                        raise RuntimeError('DevTools native binary verification failed')
                print(f'[DEVTOOLS] {name} already installed and verified', flush=True)
                continue
        pending = _devtools_download_partial(builds, artifact['release'], artifact['filename'])
        _download_public_devtools(base + '/' + artifact['filename'], pending,
                                  length=artifact['bytes'], digest=artifact['sha256'])
        _stage_devtools_zip(pending, root, artifact['release'], artifact)
        pending.unlink(missing_ok=True)
    if component == 'all':
        # Keep the existing full-SDK readiness contract for the guest launcher.
        # Individual packages do not claim a complete guest environment.
        records = [json.loads((destination / name / 'stage-receipt.json').read_text())
                   for name in selected]
        if not _verify_native_devtools(destination):
            raise RuntimeError('DevTools native binary verification failed')
        merged = {key: value for record in records for key, value in record['files'].items()}
        receipt = {'schema': _CinterForgeSettings.FOUR_SCHEMA, 'release': release,
                   'target': 'devtools', 'source': 'public', 'files': merged,
                   'artifact': {'components': artifacts},
                   'bedrock': 'excluded-until-app-eula-acceptance'}
        pending = destination / 'stage-receipt.pending'
        pending.write_text(json.dumps(receipt, indent=2, sort_keys=True) + '\n')
        pending.replace(destination / 'stage-receipt.json')
    return 0


def install_devtools(source_path: str | None = None, *, update: bool = False,
                     component: str = 'all', distribution: str | None = None) -> int:
    """Explicit selected-component install or pinned-workspace update."""
    if update:
        if source_path is not None:
            raise ValueError('devtools update uses the previously installed Source directory')
        builds = _devtools_builds_root()
    else:
        if not source_path:
            raise ValueError('Usage: devtools install <path/to/source> [component]')
        builds = _builds_from_source(source_path)
    if (component == 'all' and not update and _setup_receipt_verifies_toolchains(builds)
            and _verify_native_devtools(builds)):
        _save_devtools_builds_root(builds)
        _activate_selected_devtools()
        return 0
    result = _install_devtools_components(builds, component=component, distribution=distribution)
    if result == 0 and component == 'all':
        _save_devtools_builds_root(builds)
        _activate_selected_devtools()
    return result


def _selected_devtools_receipt() -> tuple[Path, Path, dict]:
    builds = _devtools_builds_root()
    destination = _devtools_destination(_devtools_release())
    receipt = destination / 'stage-receipt.json'
    if receipt.is_symlink() or not receipt.is_file():
        if _setup_receipt_verifies_toolchains(builds):
            return builds, destination, {'source': 'setup', 'release': _devtools_release()}
        raise RuntimeError('DevTools installation missing at ' + str(application_root() / 'Toolchains'))
    record = json.loads(receipt.read_text(encoding='utf-8'))
    if record.get('target') != 'devtools':
        raise RuntimeError('Invalid DevTools receipt: ' + str(receipt))
    return builds, destination, record


def version_devtools() -> int:
    builds, _destination, record = _selected_devtools_receipt()
    print('DevTools: ' + str(record.get('release', 'unknown')))
    print('Source: ' + str(record.get('source', 'unknown')))
    print('Toolchains: ' + str(application_root() / 'Toolchains'))
    print('SHA-256: ' + str(record.get('artifact', {}).get('sha256', 'Setup-verified')))
    return 0


def _media_tool_inventory(builds: Path) -> list[tuple[str, str, str]]:
    """Read-only inventory of staged developer tools, never launches a guest."""
    tools = application_root() / 'Toolchains'
    mac = tools / 'mac/env/bin'
    windows = tools / 'Windows/MSYS2/ucrt64/bin'
    entries = []
    from host.devtools.assimp_library import prebuilt_assimp
    try:
        assimp = prebuilt_assimp(tools / 'mac/env')
        assimp_location = str(assimp['path'])
    except (OSError, RuntimeError):
        assimp_location = 'MISSING'
    entries.append(('macOS ARM64', 'Assimp SDK', assimp_location))
    for label, filename in (('FFmpeg', 'ffmpeg'),
                             ('FFprobe', 'ffprobe'), ('ImageMagick', 'magick')):
        file = mac / filename
        entries.append(('macOS ARM64', label, str(file) if file.is_file() and not file.is_symlink() else 'MISSING'))
    for label, filename in (('Assimp', 'assimp.exe'), ('FFmpeg', 'ffmpeg.exe'),
                             ('FFprobe', 'ffprobe.exe'), ('ImageMagick', 'magick.exe')):
        file = windows / filename
        entries.append(('Windows x64', label, str(file) if file.is_file() and not file.is_symlink() else 'MISSING'))
    # The Linux tools live in the managed x86-64 Docker image; checking the
    # recipe or a same-named file on the Mac would incorrectly claim readiness.
    cross = tools / 'WindowsCross'
    images = tuple(cross.glob('*.tar')) if cross.is_dir() and not cross.is_symlink() else ()
    for label in ('Assimp', 'FFmpeg', 'FFprobe', 'ImageMagick'):
        entries.append(('Linux x86-64', label,
                        'staged image (use devtools report for executed probes)' if images else 'MISSING'))
    return entries


def list_devtools() -> int:
    builds, _, record = _selected_devtools_receipt()
    print('CinterForge DevTools — ' + str(record.get('release', 'unknown')))
    for platform_name, label, status in _media_tool_inventory(builds):
        print(f'  {platform_name:<14} {label:<12} {status}', flush=True)
    print('Run devtools report for the complete toolchain inventory.', flush=True)
    return 0


def report_devtools() -> int:
    """Write the explicit selected toolchain inventory into CinterForge/Logs."""
    builds, _destination, record = _selected_devtools_receipt()
    tools = application_root() / 'Toolchains'
    names = ('mac/env/bin/colima', 'mac/env/bin/docker',
             'mac/env/bin/cmake', 'mac/env/bin/ninja',
             'Windows/MSYS2/usr/bin/bash.exe', 'WindowsCross')
    installed_release = str(record.get('release', 'unknown'))
    staged_release = _devtools_release()
    lines = ['# CinterForge DevTools', '',
             'Installed release: ' + installed_release, '',
             'Staged release (this Terminal): ' + staged_release, '',
             'Source: ' + str(record.get('source', 'unknown')), '',
             'Toolchains: `' + str(tools) + '`', '',
             '| Component | Present |', '|---|---|']
    for name in names:
        path = tools / name
        present = path.exists() and not path.is_symlink()
        lines.append('| `' + name + '` | ' + ('yes' if present else 'MISSING') + ' |')
    lines.extend(['', '| Platform | Media tool | Source |', '|---|---|---|'])
    for platform_name, label, state in _media_tool_inventory(builds):
        lines.append(f'| {platform_name} | {label} | `{state}` |')
    lines.append('')
    lines.append('Managed archive members: ' + str(len(record.get('files', {}))))
    location = application_root() / 'Logs/CinterForgeTerminal/DevToolsReport.md'
    if location.parent.is_symlink():
        raise RuntimeError('Unsafe toolchain report directory')
    location.parent.mkdir(parents=True, exist_ok=True)
    import tempfile
    with tempfile.NamedTemporaryFile('w', encoding='utf-8', dir=location.parent,
                                     prefix='devtools-report-', delete=False) as handle:
        temp = Path(handle.name)
        handle.write('\n'.join(lines) + '\n')
    temp.replace(location)
    print('Installed DevTools version: ' + installed_release, flush=True)
    print('Staged DevTools version (this Terminal): ' + staged_release, flush=True)
    print('DevTools report: ' + str(location), flush=True)
    return 0


def uninstall_devtools() -> int:
    """Delete only verifiably owned toolchain members; retain all user outputs."""
    pin = _devtools_builds_pin()
    if pin is None or not pin.is_file() or pin.is_symlink():
        raise RuntimeError('No explicit DevTools installation to uninstall')
    builds = _devtools_builds_root()
    destination = _devtools_destination(_devtools_release())
    receipt = destination / 'stage-receipt.json'
    if receipt.is_symlink() or not receipt.is_file():
        raise RuntimeError('Missing managed DevTools receipt; refusing to delete shared toolchains')
    record = json.loads(receipt.read_text(encoding='utf-8'))
    files = record.get('files')
    if (record.get('source') != 'public' or not isinstance(files, dict) or
            not files or record.get('target') != 'devtools'):
        raise RuntimeError('No complete managed-file inventory; refusing unsafe uninstall')
    toolchains = application_root() / 'Toolchains'
    if toolchains.is_symlink():
        raise RuntimeError('Unsafe shared Toolchains redirect')
    print(f'[DEVTOOLS] Remove {len(files)} verified managed files from {toolchains}', flush=True)
    print('Other applications, outputs, and user-authored files will be preserved.', flush=True)
    if input('Type UNINSTALL to confirm: ').strip() != 'UNINSTALL':
        return 1
    from pathlib import PurePosixPath
    from runtime.CinterForgeNodeTools import verified_derived_launcher
    derived = {name for name in files if verified_derived_launcher(
        toolchains / 'mac/env', name, files)}
    deleted = 0
    for name, sha in files.items():
        parts = PurePosixPath(name).parts
        if name == 'DevTools/README.txt':
            target = destination / 'README.txt'
        elif (len(parts) >= 4 and parts[:3] == ('DevTools', 'Builds', 'Toolchains') and
              '..' not in parts and '.' not in parts and '\\' not in name):
            target = application_root().joinpath(*parts[2:])
        else:
            raise RuntimeError('Unsafe managed member: ' + name)
        if not isinstance(sha, str) or len(sha) != 64:
            raise RuntimeError('Invalid managed SHA-256: ' + name)
        for ancestor in target.parents:
            if ancestor in (builds.parent, application_root().parent):
                break
            if ancestor.is_symlink():
                raise RuntimeError('Unsafe managed-file parent: ' + str(ancestor))
        if (target.is_file() and not target.is_symlink() and
                (_file_sha256(target) == sha or name in derived)):
            target.unlink()
            deleted += 1
    # Keep a stale receipt from authorizing a second destructive operation.
    receipt.unlink()
    print(f'[DEVTOOLS] removed {deleted} unchanged managed files; other content preserved', flush=True)
    return 0


def devtools_help() -> int:
    from runtime.CinterForgeCommands import DEVTOOLS_HELP
    print(DEVTOOLS_HELP)
    return 0

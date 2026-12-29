"""Signed Mac offline installer catalog contract (no network or executable loading).

The same inventory is used by Publish, Setup and the installed Card service.
The small manifest stays inside the signed app. Only existing JPEG Card data
and its catalog metadata may be supplied outside that app.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import tempfile

MANIFEST = 'OfflineCatalog.json'
CATALOG_METADATA = 'cinterforge_catalog_metadata.json'
SCHEMA = 'cinterforge.mac.offline-catalog.v1'
APP_RELATIVE = Path('Contents/Resources/Builds/CardService')


def _digest(path: Path) -> str:
    with path.open('rb') as source:
        return hashlib.file_digest(source, 'sha256').hexdigest()


def _safe_file(path: Path) -> bool:
    return path.is_file() and not any(p.is_symlink() for p in (path, *path.parents))


def _member(name: str) -> bool:
    return name == CATALOG_METADATA or bool(re.fullmatch(
        r'(?:Packs|Templates)/[A-Za-z0-9][A-Za-z0-9._-]*\.jpg', name))


def _members(catalog: Path) -> dict[str, Path]:
    if not catalog.is_dir() or any(p.is_symlink() for p in (catalog, *catalog.parents)):
        raise RuntimeError(f'Missing or redirected offline Catalog: {catalog}')
    files = {}
    for path in catalog.rglob('*'):
        name = path.relative_to(catalog).as_posix()
        if path.is_symlink():
            raise RuntimeError(f'Offline Catalog contains a symlink: {name}')
        if path.is_dir() and name in ('Packs', 'Templates'):
            continue
        if not path.is_file() or not _member(name) or name.casefold() in {n.casefold() for n in files}:
            raise RuntimeError(f'Unexpected offline Catalog member: {name}')
        if name.endswith('.jpg'):
            with path.open('rb') as stream:
                if stream.read(3) != b'\xff\xd8\xff':
                    raise RuntimeError(f'Offline Catalog Card is not JPEG: {name}')
        files[name] = path
    if CATALOG_METADATA not in files or not any(n.startswith('Packs/') for n in files):
        raise RuntimeError('Offline Catalog must contain its metadata and Pack Cards')
    return files


def inventory(catalog: Path) -> bytes:
    files = _members(catalog)
    data = {'schema': SCHEMA, 'files': {n: {'bytes': p.stat().st_size, 'sha256': _digest(p)}
                                      for n, p in sorted(files.items())}}
    return (json.dumps(data, sort_keys=True, separators=(',', ':')) + '\n').encode()


def records(raw: bytes) -> dict:
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get('schema') != SCHEMA or set(data) != {'schema', 'files'}:
        raise RuntimeError('Invalid signed offline Catalog manifest')
    files = data['files']
    if (not isinstance(files, dict) or CATALOG_METADATA not in files or
            not any(n.startswith('Packs/') for n in files) or
            len({n.casefold() for n in files}) != len(files)):
        raise RuntimeError('Incomplete signed offline Catalog inventory')
    for n, row in files.items():
        if (not _member(n) or not isinstance(row, dict) or set(row) != {'bytes', 'sha256'} or
                type(row['bytes']) is not int or row['bytes'] <= 0 or
                not isinstance(row['sha256'], str) or not re.fullmatch('[0-9a-f]{64}', row['sha256'])):
            raise RuntimeError(f'Invalid signed offline Catalog member: {n}')
    return files


def identity(raw: bytes) -> str:
    records(raw)
    return hashlib.sha256(raw).hexdigest()


def verify(catalog: Path, raw: bytes) -> None:
    expected = records(raw)
    actual = _members(catalog)
    if set(expected) != set(actual):
        raise RuntimeError('Offline Catalog inventory mismatch: missing=' +
                           str(sorted(set(expected) - set(actual))) + ', unexpected=' +
                           str(sorted(set(actual) - set(expected))))
    for n, row in expected.items():
        path = actual[n]
        if path.stat().st_size != row['bytes'] or _digest(path) != row['sha256']:
            raise RuntimeError(f'Offline Catalog checksum mismatch: {n}')


def verify_installed(catalog: Path, raw: bytes) -> None:
    """Verify the signed release's members in the one native Catalog.

    Catalog is mutable product data, not an immutable release directory.
    Additional catalog entries are reconciled by the existing Server owner.
    """
    for name, row in records(raw).items():
        path = catalog / name
        if not _safe_file(path):
            raise RuntimeError(f'Required installed Catalog member missing or redirected: {path}; reinstall from the intact disk image')
        if path.stat().st_size != row['bytes'] or _digest(path) != row['sha256']:
            raise RuntimeError(f'Installed Catalog checksum mismatch: {path}; reinstall from the intact disk image')


def install_local(catalog: Path, raw: bytes, user_root: Path) -> Path:
    """Setup installs verified media into the canonical native Catalog.

    Stage and verify all input bytes before changing any managed file. Keep
    unrelated user data, skip identical bytes, and commit metadata last.
    """
    verify(catalog, raw)
    destination = user_root / 'Catalog'
    scratch = user_root / 'Intermediates/CinterForgeTerminal/PluginSync'
    expected = records(raw)
    for path in (destination, scratch, destination / 'Packs', destination / 'Templates'):
        if any(p.is_symlink() or (p.exists() and not p.is_dir()) for p in (path, *path.parents)):
            raise RuntimeError(f'Unsafe installed Catalog directory: {path}')
    for name in expected:
        path = destination / name
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise RuntimeError(f'Unsafe installed Catalog member: {path}')
    scratch.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='CatalogInstall-', dir=scratch) as directory:
        candidate = Path(directory) / 'Catalog'
        shutil.copytree(catalog, candidate)
        verify(candidate, raw)
        for name in sorted(expected, key=lambda n: (n == CATALOG_METADATA, n)):
            target = destination / name
            if _safe_file(target) and target.stat().st_size == expected[name]['bytes'] and _digest(target) == expected[name]['sha256']:
                continue
            target.parent.mkdir(parents=True, exist_ok=True)
            os.replace(candidate / name, target)
    verify_installed(destination, raw)
    return destination


def _selection(service: Path, user_root: Path) -> tuple[Path, bytes | None]:
    bundled = service / 'Catalog'
    pointer = service / MANIFEST
    if not pointer.exists() and not pointer.is_symlink():
        if bundled.is_symlink() or not bundled.resolve().is_relative_to(service.resolve()):
            raise RuntimeError(f'Bundled Catalog is redirected: {bundled}')
        return bundled, None
    if not _safe_file(pointer) or bundled.exists() or bundled.is_symlink():
        raise RuntimeError('Invalid or ambiguous signed offline Catalog reference')
    raw = pointer.read_bytes()
    records(raw)
    # There is no system-wide or hash-addressed runtime seed. The signed
    # reference authenticates the ordinary native Catalog installed from media.
    return user_root / 'Catalog', raw


def select(service: Path, user_root: Path) -> Path:
    """Select the existing native Catalog or immutable bundled distribution input."""
    return _selection(service, user_root)[0]


def resolve(service: Path, user_root: Path) -> Path:
    """Authenticate the selected release data at the consuming service."""
    source, raw = _selection(service, user_root)
    if raw is not None:
        verify_installed(source, raw)
    return source

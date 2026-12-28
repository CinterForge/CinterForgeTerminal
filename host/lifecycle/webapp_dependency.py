"""Consume the real WebApp-owned site for Terminal application Build.

The Website/WebApp lifecycle owns the 2026 bundle and its manifest. Terminal
copies only its integrated site, not the corporate site or restricted preview
server. The installed site is outside Terminal's privileged HTTP static tree.
No runtime source checkout, regeneration, or checksum launch gate is introduced.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil

BUNDLE = Path('WebApps/CinterForgeWebApp/2026')
SITE = BUNDLE / 'websites/dev'
SCHEMA = 'cinterforge.webapp.bundle.v1'
SITE_PREFIX = 'websites/dev/'
_REQUIRED = frozenset({
    'index.html',
    'Code/CinterForge.js',
    'Code/Workspaces/Workspaces.json',
    'cinterforge-web-components.json',
    'codeoss/out/vs/code/browser/workbench/workbench.html',
    'blockbench/index.html',
})
_HOST_METADATA = frozenset({
    '.DS_Store', '.AppleDouble', '__MACOSX', '.Spotlight-V100',
    '.Trashes', '.fseventsd', '.TemporaryItems',
})


def _metadata(path: PurePosixPath) -> bool:
    return any(part in _HOST_METADATA or part.startswith('._') for part in path.parts)


def _digest(path: Path) -> str:
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _safe_relative(value: str) -> PurePosixPath:
    if (not isinstance(value, str) or not value or '\\' in value or ':' in value
            or any(part in ('', '.', '..') for part in value.split('/'))):
        raise RuntimeError(f'Unsafe WebApp manifest path: {value!r}')
    return PurePosixPath(value)


def _require_directory(path: Path) -> None:
    if any(parent.is_symlink() for parent in (path, *path.parents)) or not path.is_dir():
        raise RuntimeError(f'Missing or unsafe WebApp directory: {path}')


def _inventory(site: Path) -> dict[str, Path]:
    _require_directory(site)
    files = {}
    for path in site.rglob('*'):
        relative = path.relative_to(site).as_posix()
        if _metadata(PurePosixPath(relative)):
            continue
        _safe_relative(relative)
        if path.is_symlink():
            raise RuntimeError(f'Unexpected WebApp symlink: {path}')
        if path.is_dir():
            continue
        if not path.is_file():
            raise RuntimeError(f'Unsupported WebApp member: {path}')
        files[relative] = path
    return files


def workspace_site_files(builds: Path) -> dict[str, Path]:
    """Verify the complete site against the existing owner manifest at Build."""
    return workspace_bundle_files(Path(builds) / BUNDLE)


def workspace_bundle_files(bundle: Path) -> dict[str, Path]:
    manifest = bundle / 'manifest.json'
    if not manifest.is_file() or manifest.is_symlink():
        raise FileNotFoundError(
            f'WebApp owner Build manifest missing: {manifest}'
        )
    _require_directory(bundle)
    doc = json.loads(manifest.read_text(encoding='utf-8'))
    if (doc.get('schema') != SCHEMA or doc.get('version') != '2026'
            or doc.get('launchable_webapps') != ['CinterForgeWebApp']
            or not isinstance(doc.get('files'), dict)):
        raise RuntimeError(f'Invalid WebApp owner manifest: {manifest}')
    expected = {}
    folded = set()
    for name, digest in doc['files'].items():
        if not name.startswith(SITE_PREFIX):
            continue
        relative = name[len(SITE_PREFIX):]
        path = _safe_relative(relative)
        if _metadata(path):
            continue
        if (not isinstance(digest, str) or not re.fullmatch('[0-9a-f]{64}', digest)
                or relative.casefold() in folded):
            raise RuntimeError(f'Invalid or colliding WebApp manifest entry: {name}')
        folded.add(relative.casefold())
        expected[relative] = digest
    if not _REQUIRED <= expected.keys():
        raise RuntimeError(f'Incomplete WebApp owner site: {sorted(_REQUIRED - expected.keys())}')
    actual = _inventory(bundle / 'websites/dev')
    if actual.keys() != expected.keys():
        raise RuntimeError('WebApp site inventory mismatch: '
                           f'missing={sorted(expected.keys() - actual.keys())}; '
                           f'extra={sorted(actual.keys() - expected.keys())}')
    for relative, source in actual.items():
        if _digest(source) != expected[relative]:
            raise RuntimeError(f'WebApp owner site hash mismatch: {source}')
    return actual


def stage_workspace_site(builds: Path, embedded: Path) -> None:
    """Copy the verified site into the existing application resource tree."""
    files = workspace_site_files(builds)
    destination = embedded / SITE
    owner = (Path(builds) / SITE).resolve()
    target = destination.resolve()
    if target.is_relative_to(owner) or owner.is_relative_to(target):
        raise RuntimeError(f'Installed WebApp site overlaps owner Build: {destination}')
    if any(path.is_symlink() for path in (destination, *destination.parents)):
        raise RuntimeError(f'Unsafe installed WebApp site: {destination}')
    if destination.exists():
        if not destination.is_dir():
            raise RuntimeError(f'Invalid installed WebApp site: {destination}')
        shutil.rmtree(destination)
    try:
        for relative, source in files.items():
            output = destination / relative
            output.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, output)
            if _digest(output) != _digest(source):
                raise RuntimeError(f'Installed WebApp site hash mismatch: {output}')
    except BaseException:
        if destination.exists():
            shutil.rmtree(destination)
        raise


def verify_workspace_site(builds: Path, embedded: Path) -> None:
    """Test installed site bytes against the current verified owner artifact."""
    expected = workspace_site_files(builds)
    actual = _inventory(embedded / SITE)
    if actual.keys() != expected.keys():
        raise RuntimeError(f'Installed WebApp site inventory mismatch: {embedded / SITE}')
    for relative, source in expected.items():
        if _digest(actual[relative]) != _digest(source):
            raise RuntimeError(f'Installed WebApp site is stale: {actual[relative]}')

"""Inspect the installed owner SDK; retire redundant legacy collection copies."""
from pathlib import Path, PurePosixPath
import hashlib
import json
import shutil


def _regular(root, name):
    rel = PurePosixPath(name)
    if (not rel.parts or rel.is_absolute() or '..' in rel.parts or '\\' in name
            or ':' in name or any(part.startswith('.') for part in rel.parts)):
        raise ValueError('Unsafe RuntimeSDK member: ' + name)
    path = root.joinpath(*rel.parts)
    if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)):
        raise ValueError('Missing or linked RuntimeSDK member: ' + str(path))
    return path


def release_root():
    from runtime.CinterForgeCommands import _packaged_craftmaster
    root = _packaged_craftmaster().parent.parent/'data/Projects/RuntimeSDK'
    if not (root / 'Manifest.json').is_file() or any(p.is_symlink() for p in (root, *root.parents)):
        raise FileNotFoundError('RuntimeSDK missing: ' + str(root) + '; stage the SDK first')
    return root


def retire_legacy_copy(projects):
    """Remove an intact old managed copy only. Never discard author edits or notes.

    Any unverified legacy files remain on disk, but are never executable SDK input.
    """
    dest = Path(projects).absolute()/'RuntimeSDK'
    if not dest.exists() and not dest.is_symlink():
        return {'changed': False}
    if not dest.is_dir() or any(p.is_symlink() for p in (dest, *dest.parents)):
        return {'changed': False, 'preserved': str(dest)}
    try:
        doc = json.loads(_regular(dest, 'Manifest.json').read_text('utf-8'))
        if doc.get('schema') != 'cinterforge.runtime-sdk.v1' or not isinstance(doc.get('files'), dict):
            raise ValueError('Unrecognized SDK manifest')
        actual = {}
        from runtime.CinterForgeStoryFolders import debris
        for path in dest.rglob('*'):
            rel = path.relative_to(dest)
            if path.is_symlink():
                raise ValueError('Linked legacy SDK member')
            if any(debris(part) for part in rel.parts):
                continue
            if not path.is_file() and not path.is_dir():
                raise ValueError('Nonregular legacy SDK member')
            if path.is_file() and rel.as_posix() != 'Manifest.json':
                actual[rel.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != doc['files']:
            raise ValueError('Legacy SDK has local changes or unrelated files')
    except (OSError, ValueError, TypeError, AttributeError):
        print('Preserving locally modified legacy SDK (not loaded): '+str(dest), flush=True)
        return {'changed': False, 'preserved': str(dest)}
    # The manifest and every owned file have been verified; no source is lost.
    shutil.rmtree(dest)
    return {'changed': True}


def starter_members(root):
    """New Story consumes only sealed CraftMaster-owned template members."""
    root = Path(root)
    doc = json.loads(_regular(root, 'Manifest.json').read_text('utf-8'))
    if doc.get('schema') != 'cinterforge.runtime-sdk.v1':
        raise ValueError('Invalid RuntimeSDK manifest')
    prefix = 'Examples/StoryStarter/'
    members = {}
    for name, digest in doc['files'].items():
        if not name.startswith(prefix):
            continue
        path = _regular(root, name)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('Story template hash mismatch: ' + name)
        members[name[len(prefix):]] = path
    if not {'Source/Code/JavaScript/Game.js', 'Source/Media/Things/gold-coin/entity.json',
            'Source/Media/Things/popcorn/entity.json', 'Source/Media/Sounds/Welcome.mp3'} <= members.keys():
        raise ValueError('Story template missing from RuntimeSDK; rebuild and stage CraftMaster')
    return members

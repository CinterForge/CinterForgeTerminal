"""Read the CraftMaster-owned staged RuntimeSDK for Terminal packaging."""
from pathlib import Path
import hashlib
import json
import os


def distribution(builds):
    return Path(builds) / 'Applications/CinterForgeCraftMaster/RuntimeSDK/Stage/RuntimeSDK'


def _debris(path):
    return any(p in ('.DS_Store', '__MACOSX', '__pycache__', '.git') or p.startswith('._') or p.endswith('.pyc') for p in path.parts)


def release_members(builds):
    """Return only manifest-owned files from a verified staged distribution."""
    from pathlib import PurePosixPath
    root = distribution(builds)
    manifest = root/'Manifest.json'
    if not manifest.is_file() or any(p.is_symlink() for p in (manifest, *manifest.parents)):
        raise ValueError('RuntimeSDK not staged; run CraftMaster ./Cinter all all')
    doc = json.loads(manifest.read_text('utf-8'))
    if doc.get('schema') != 'cinterforge.runtime-sdk.v1':
        raise ValueError('Unsupported RuntimeSDK manifest')
    result = {'Manifest.json': manifest}
    for name, digest in doc['files'].items():
        rel = PurePosixPath(name)
        if (not rel.parts or rel.is_absolute() or '..' in rel.parts or '\\' in name or ':' in name
                or _debris(rel) or name == 'Manifest.json'):
            raise ValueError('Unsafe RuntimeSDK member: '+name)
        path = root.joinpath(*rel.parts)
        if (not path.is_file() or any(p.is_symlink() for p in (path,*path.parents))
                or hashlib.sha256(path.read_bytes()).hexdigest() != digest):
            raise ValueError('Invalid staged RuntimeSDK member: '+name)
        result[name] = path
    return result

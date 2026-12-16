"""Read bundled Server resources, or the verified ServerSDK Stage in development."""
import hashlib
import json
import os
from pathlib import Path

def resource(name, packaged):
    from runtime.CinterForgeSettings import ASSETS
    bundled = ASSETS / packaged
    if bundled.is_file() and not bundled.is_symlink():
        return bundled
    builds = Path(os.environ.get('CINTER_BUILDS_ROOT') or ASSETS.parents[1] / 'Builds')
    root = builds / 'Applications/CinterForgeServer/ServerSDK/Stage/ServerSDK'
    path = root / name
    manifest = root / 'Manifest.json'
    if not all(p.is_file() and not any(q.is_symlink() for q in (p,*p.parents)) for p in (manifest,path)):
        raise RuntimeError('Missing ServerSDK resource: ' + name + '; stage Server first')
    doc = json.loads(manifest.read_text('utf-8'))
    if doc.get('schema') != 'cinterforge.server-sdk.v1' or doc['files'].get(name) != hashlib.sha256(path.read_bytes()).hexdigest():
        raise RuntimeError('ServerSDK resource hash mismatch: ' + name)
    return path

def if_titles():
    return resource('Common/InteractiveFiction/if_titles.json','data/if_titles.json')

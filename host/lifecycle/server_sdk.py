"""Resolve Server-owned SDK inputs; Terminal never authors shared hosting assets."""
from pathlib import Path
import hashlib
import json
import os
import runpy
import subprocess
import sys

def root():
    repo = Path(__file__).resolve().parents[2]
    local = repo.parent / 'CinterForgeServer/ServerSDK'
    if local.is_dir():
        return local
    builds = Path(os.environ.get('CINTER_BUILDS_ROOT') or repo.parent / 'Builds')
    staged = builds / 'Applications/CinterForgeServer/ServerSDK/Stage/ServerSDK'
    if not (staged / 'Manifest.json').is_file():
        raise RuntimeError('ServerSDK missing; complete Server Setup, Build and Stage')
    return staged

def member(name, *, builds=None):
    base = (Path(builds) / 'Applications/CinterForgeServer/ServerSDK/Stage/ServerSDK') if builds is not None else root()
    path = base / name
    if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)):
        raise RuntimeError('Missing or linked ServerSDK member: ' + str(path))
    manifest = base / 'Manifest.json'
    if manifest.is_file():
        digest = json.loads(manifest.read_text('utf-8'))['files'].get(name)
        if digest != hashlib.sha256(path.read_bytes()).hexdigest():
            raise RuntimeError('ServerSDK member hash mismatch: ' + name)
    return path

def load(name):
    return runpy.run_path(str(member(name)))


def import_member(name):
    import importlib
    import sys
    base = root()
    member(name.replace('.', '/') + '.py')
    parent = str(base.parent)
    sys.path.insert(0, parent)
    try:
        return importlib.import_module('ServerSDK.' + name)
    finally:
        sys.path.remove(parent)


def hosting_assets(builds):
    """Exact Server Stage outputs needed by the installed CraftMaster controller."""
    builds = Path(builds)
    owner = builds.parent / 'CinterForgeServer'
    if owner.exists():
        subprocess.run([sys.executable, '-B', '-c',
                        'from cf.build_cinterforge.runtime.developer_runtime_bundle import verify_hosting_status; verify_hosting_status()'],
                       cwd=owner, env=dict(os.environ, CINTER_BUILDS_ROOT=str(builds), PYTHONPATH=str(owner)), check=True)
    base = builds / 'Applications/CinterForgeServer'
    relative = 'Staged/0.1.0/CinterForgeRuntime-0.1.0.zip'
    staged = base / relative
    built = base / staged.name
    for path in (staged, built):
        if not path.is_file() or any(p.is_symlink() for p in (path, *path.parents)):
            raise RuntimeError('Missing Server Bedrock hosting artifact; complete Server Build and Stage: ' + str(path))
    with staged.open('rb') as stream:
        digest = hashlib.file_digest(stream, 'sha256').hexdigest()
    with built.open('rb') as stream:
        if hashlib.file_digest(stream, 'sha256').hexdigest() != digest:
            raise RuntimeError('Server Bedrock hosting Build and Stage differ')
    return {'CinterForgeServer/' + relative: staged,
            'CinterForgeServer/ServerSDK/Stage/ServerSDK/Bedrock/Display/launch.py':
                member('Bedrock/Display/launch.py', builds=builds)}

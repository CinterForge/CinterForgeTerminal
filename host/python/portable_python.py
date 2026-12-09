"""Terminal-specific native bootstrap; pinned extraction belongs to ServerSDK."""
from host.lifecycle.server_sdk import load
globals().update({k:v for k,v in load('Common/Hosting/portable_python.py').items() if not k.startswith('__')})

def provision(builds: Path, system: str, arch: str, *, name: str = 'cinterterminalenv') -> Path:
    """Provision and execute the target-native runtime; never accept a foreign stub."""
    builds = builds.resolve()
    if builds.name != 'Builds' or not builds.is_dir():
        raise ValueError('Portable Python must be provisioned in existing sibling Builds')
    try:
        triplet, expected = PACKAGES[(system, arch)]
    except KeyError as exc:
        raise RuntimeError(f'Unsupported portable Python target: {system}/{arch}') from exc
    if not (name == 'cinterterminalenv'):
        raise ValueError('This pinned standard-library bootstrap is not a product Python environment')
    root = builds / 'Python/Environments' / system / arch / name
    receipt = root / 'cinterforge-requirements.json'
    if root.exists():
        if not receipt.is_file():
            raise RuntimeError(f'Incomplete existing portable Python, refusing overwrite: {root}')
        data = json.loads(receipt.read_text(encoding='utf-8'))
        if (data.get('schema') != SCHEMA or data.get('platform') != system or
                data.get('arch') != arch or data.get('name') != name or
                data.get('python') != VERSION or data.get('source_sha256') != expected):
            raise RuntimeError(f'Existing portable Python does not match pinned release: {root}')
        _inspect(root, system, VERSION)
        if system == 'win':
            from host.windows.windows_winpty import ensure as ensure_winpty
            ensure_winpty(builds, root)
        return root
    filename = archive_spec(builds, system, arch)['filename']
    cache = acquire_archive(builds, system, arch)
    root.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='cinterterminalenv-', dir=root.parent) as scratch:
        candidate = Path(scratch) / name
        _extract_portable(cache, candidate)
        exe = _binary(candidate, system)
        if system != 'win':
            if not exe.is_file():
                # The upstream `install_only` layout has bin/python3; keep an
                # independent executable copy, never a release symlink.
                original = candidate / 'bin/python3'
                if not original.is_file():
                    raise RuntimeError('Portable Python distribution lacks bin/python3')
                shutil.copy2(original, exe)
            exe.chmod(exe.stat().st_mode | 0o111)
        _inspect(candidate, system, VERSION)
        receipt_data = {'schema': SCHEMA, 'name': name, 'platform': system,
                        'arch': arch, 'python': VERSION, 'source_url': ROOT_URL + filename,
                        'source_sha256': expected, 'distribution': 'python-build-standalone-install-only'}
        receipt_in_candidate = candidate / 'cinterforge-requirements.json'
        receipt_in_candidate.write_text(json.dumps(receipt_data, indent=2, sort_keys=True) + '\n', encoding='utf-8')
        candidate.rename(root)
    _inspect(root, system, VERSION)
    if system == 'win':
        from host.windows.windows_winpty import ensure as ensure_winpty
        ensure_winpty(builds, root)
    return root

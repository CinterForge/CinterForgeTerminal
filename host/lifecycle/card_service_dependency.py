"""Build-time composition of the Server-owned staged CinterEnv and application.

Never install dependencies at application launch. The Server environment archive
is already produced by the Server lifecycle; Terminal verifies it as a consumer.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import zipfile


def stage_card_catalog(builds: Path, destination: Path, *, local_manifest: Path | None = None,
                       ownership_path: Path | None = None) -> None:
    """Bundle verified Packs and only Templates without an exact Pack owner.

    Raw provider databases and optional model weights are never copied here.
    The native runtime reconciles its mutable installed content from this catalog.
    """
    builds = builds.resolve()
    generation = json.loads((builds / 'Templates/Manifest/template_generation_report.json').read_text(encoding='utf-8'))
    packs = json.loads((builds / 'Packs/Manifest/pack_dlc_manifest.json').read_text(encoding='utf-8'))
    manifest = local_manifest if local_manifest is not None else builds / 'Packs/Manifest/plugins_distribution.json'
    if not manifest.is_file():
        raise RuntimeError('Publish or Setup Plugins before staging the Card service catalog')
    distribution = json.loads(manifest.read_text(encoding='utf-8'))
    if bool(distribution.get('local_development')) != (local_manifest is not None):
        raise RuntimeError('Local Catalog must not enter the release lifecycle')
    if distribution.get('schema') != 'cinterforge.plugins.distribution.v2':
        raise RuntimeError('Card service requires the current Plugins distribution manifest')
    if (generation.get('payload_format') != 'template-svg-rendered-v3' or
            distribution.get('catalog', {}).get('template_payload_format') != 'template-svg-rendered-v3'):
        raise RuntimeError('Card service requires current native Card Templates; rebuild and publish Plugins')
    records = {row['path']: row for row in distribution['files']}
    svg_root = builds / 'Templates/SVG'
    if not svg_root.is_dir():
        raise FileNotFoundError(f'Missing canonical template source: {svg_root}')
    expected = {path.stem for path in svg_root.rglob('*.svg')
                if not any(part.startswith('.') or part == '__MACOSX'
                           for part in path.relative_to(svg_root).parts)}
    templates = generation['templates']
    if 'CONV-CINTER' in expected and not distribution.get('catalog', {}).get('builtin_model'):
        raise RuntimeError('Plugins publication is missing bundled Cinter model metadata; publish Plugins beta')
    if (not expected or len(templates) != len(expected)
            or {entry['template'] for entry in templates} != expected):
        raise RuntimeError('Card service requires the full current Plugins template generation report')
    if packs.get('schema') != 'cinterforge.pack_dlc_manifest.v1' or not packs.get('packs'):
        raise RuntimeError('Card service requires the current Plugins Pack manifest')

    def copy_card(source, relative):
        if (not source.is_file() or source.is_symlink()
                or not source.resolve().is_relative_to(builds)):
            raise RuntimeError(f'Missing or invalid generated Card: {source}')
        with source.open('rb') as stream:
            if stream.read(3) != b'\xff\xd8\xff':
                raise RuntimeError(f'Generated Card is not JPEG: {source}')
        record = records.get(relative)
        if not record or record['bytes'] != source.stat().st_size:
            raise RuntimeError(f'Generated Card differs from published Plugins manifest: {source}')
        parts = relative.split('/')
        if (len(parts) != 3 or parts[0] != 'Catalog' or parts[1] not in ('Packs', 'Templates')
                or Path(parts[2]).name != parts[2] or parts[2].startswith('.') or not parts[2].endswith('.jpg')):
            raise RuntimeError(f'Invalid Catalog member: {relative}')
        target = destination.joinpath(*parts[1:])
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise RuntimeError(f'Duplicate generated Card: {relative}')
        shutil.copy2(source, target)
        if not contract.matches(target, record):
            target.unlink(missing_ok=True)
            raise RuntimeError(f'Generated Card differs from published Plugins manifest: {source}')

    def require_full(relative):
        full = records.get(relative.removeprefix('Catalog/'))
        catalog = records.get(relative)
        if not full or not catalog or any(full[key] != catalog[key] for key in ('bytes', 'sha256')):
            raise RuntimeError(f'Catalog must contain the complete payload Card: {relative}; publish Plugins beta')

    # One authored owner per identity. Only omit bytes when the designated
    # owner's staged Card actually contains the exact verified template.
    import importlib.util
    workspace = Path(__file__).resolve().parents[3]
    owner_source = workspace / 'CinterForgeServer/cf/io/CinterPluginCatalog.py'
    spec = importlib.util.spec_from_file_location('cinterforge_catalog_contract', owner_source)
    contract = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(contract)
    policy = json.loads((ownership_path or workspace / 'CinterForgePlugins/Templates/Ownership.json').read_text())
    assignments = policy.get('templates', {})
    if policy.get('schema') != 'cinterforge.template-ownership.v1' or not isinstance(assignments, dict):
        raise RuntimeError('Invalid authored Template ownership inventory')
    missing = expected - assignments.keys()
    if missing:
        raise RuntimeError('Assign a Template owner before staging: ' + ', '.join(sorted(missing)))
    owned, aliases, deferred = {}, {}, {}
    payloads = {}
    for pack in packs['packs']:
        name = pack['content_id'] + '.jpg'
        if not re.fullmatch(r'PACK-[A-Za-z0-9][A-Za-z0-9_-]*\.jpg', name) or name in payloads:
            raise RuntimeError(f'Invalid or duplicate staged Pack: {name}')
        source = builds / 'Packs/Staged' / name
        if not source.is_file() or source.is_symlink() or not source.resolve().is_relative_to(builds):
            raise RuntimeError(f'Missing or invalid staged Pack: {source}')
        payloads[name] = source
    members = {name: contract.pack_template_members(source) for name, source in payloads.items()}
    for name in sorted(expected):
        assignment = assignments[name]
        owner, kind = assignment['owner'], assignment['kind']
        if kind != 'build_time_template' and (not isinstance(owner, str) or
                not re.fullmatch(r'PACK-[A-Za-z0-9][A-Za-z0-9_-]*', owner)):
            raise RuntimeError(f'Invalid Template owner: {name} :: {owner}')
        if kind not in ('pack_member', 'pack_face', 'shared_core_pack', 'installer_listing', 'build_time_template'):
            raise RuntimeError(f'Invalid Template owner kind: {name} :: {kind}')
        leaf = name + '.jpg'
        record = records.get('Templates/' + leaf)
        if not record:
            raise RuntimeError(f'Missing generated Template record: {leaf}')
        if kind == 'build_time_template':
            # Preserve current runtime behavior until all consumers have been audited.
            deferred[leaf] = 'producer-only template; runtime removal not yet enabled'
            continue
        owner_leaf = owner + '.jpg'
        if kind in ('pack_member', 'pack_face', 'shared_core_pack') and owner_leaf in payloads:
            member = members[owner_leaf].get(leaf)
            if member and member[1] == record['bytes'] and contract.pack_template_digest(
                    payloads[owner_leaf], member) == record['sha256']:
                owned[leaf] = [owner_leaf]
                continue
            deferred[leaf] = 'owner payload does not contain the exact template'
        # Installer listings and unavailable Pack faces may be exact copies of
        # the generated template. Reuse the sealed Catalog listing in that case.
        listing = records.get('Catalog/Packs/' + owner_leaf)
        if kind in ('installer_listing', 'pack_face') and owner_leaf not in payloads and listing and all(
                listing[key] == record[key] for key in ('bytes', 'sha256')):
            aliases[leaf] = owner_leaf
            deferred.pop(leaf, None)
        elif leaf not in deferred:
            deferred[leaf] = 'designated owner not yet staged with matching bytes'
    omitted_bytes = 0
    for entry in templates:
        name = entry['template']
        if (Path(name).name != name or name.startswith('.') or
                entry.get('status') not in ('generated', 'unchanged')):
            raise RuntimeError(f'Unsuccessful template generation: {name}')
        source = builds / 'Templates/Output' / (name + '.jpg')
        if Path(entry['output']).resolve() != source.resolve():
            raise RuntimeError(f'Unexpected template output: {entry["output"]}')
        relative = f'Catalog/Templates/{name}.jpg'
        require_full(relative)
        if name + '.jpg' in owned or name + '.jpg' in aliases:
            if not contract.matches(source, records[relative]):
                raise RuntimeError(f'Generated Card differs from published Plugins manifest: {source}')
            omitted_bytes += records[relative]['bytes']
        else:
            copy_card(source, relative)
    pack_faces = {Path(relative).stem for relative in records if relative.startswith('Catalog/Packs/')}
    full_packs = {entry['content_id'] for entry in packs['packs']}
    if not full_packs.issubset(pack_faces):
        raise RuntimeError('Card service catalog is missing staged Pack payloads')
    for identity in sorted(pack_faces):
        if not identity.startswith('PACK-') or Path(identity).name != identity:
            raise RuntimeError(f'Invalid Pack content ID: {identity}')
        relative = f'Catalog/Packs/{identity}.jpg'
        if identity in full_packs:
            require_full(relative)
            source = builds / 'Packs/Staged' / (identity + '.jpg')
        else:
            source = builds / 'Intermediates/Packs/PackMasters' / (identity + '.jpg')
        copy_card(source, relative)
    distribution['pack_owned_templates'] = owned
    distribution['catalog_template_aliases'] = aliases
    distribution['template_ownership_pending'] = deferred
    distribution['template_bytes_omitted'] = omitted_bytes
    contract.pack_owned_templates(distribution, records)
    contract.catalog_template_aliases(distribution, records)
    (destination / 'cinterforge_catalog_metadata.json').write_text(json.dumps(distribution, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    omitted = len(owned) + len(aliases)
    print(f'[Card service] bundled {len(templates) - omitted} standalone Templates and {len(full_packs)} complete Packs '
          f'({len(pack_faces)} catalog Pack Cards); omitted {omitted} duplicate Templates ({omitted_bytes:,} bytes)', flush=True)
    if deferred:
        print('[Card service] Templates awaiting owner migration: ' + ', '.join(sorted(deferred)), flush=True)


MODEL_ACQUISITION_FILES = (
    'pipeline/build/models/model_pipeline.py',
    'pipeline/build/models/input/HuggingFace.csv',
    'pipeline/setup/models/model_selection.py',
)


def stage_card_application(source: Path, destination: Path) -> None:
    """Stage just the current Server Python source using the existing owner layout."""
    destination.mkdir(parents=True)
    shutil.copy2(source / 'CinterCore.py', destination / 'CinterCore.py')
    for directory in ('cf', 'ServerSDK'):
        shutil.copytree(source / directory, destination / directory, ignore=shutil.ignore_patterns(
            '.git', '.DS_Store', '._*', '__pycache__', '*.pyc', '.env', '.env.*', 'tests', '*.pem', '*.key'))
    # Both processes consume the same Terminal-owned offline distribution contract.
    # It is staged as code, never loaded from the external Catalog data directory.
    offline_contract = Path(__file__).resolve().parents[2] / 'webapp/runtime/CinterForgeOfflineCatalog.py'
    shutil.copy2(offline_contract, destination / offline_contract.name)
    # Stage executable host scripts from the trusted authored source, never
    # from JPEGs or a user's installed Card. Use a unique flat name contract.
    scripts = destination / 'PluginCode'
    scripts.mkdir()
    authored = source.parent / 'CinterForgePlugins' / 'Assistants'
    seen = set()
    for plugin in sorted(authored.glob('*/PluginCode/*.js')):
        if any(part.startswith('.') or part == '__MACOSX' for part in plugin.relative_to(authored).parts):
            continue
        if plugin.is_symlink() or plugin.parent.is_symlink() or plugin.parent.parent.is_symlink():
            raise RuntimeError(f'Unsafe authored host script: {plugin}')
        if plugin.name.casefold() in seen:
            raise RuntimeError(f'Duplicate authored host script: {plugin.name}')
        seen.add(plugin.name.casefold())
        shutil.copy2(plugin, scripts / plugin.name)
    if not {'aictrl-full.js', 'ucreg-scry.js', 'ucreg-ptcg.js', 'ucreg-ygdb.js'}.issubset(seen):
        raise RuntimeError(f'Incomplete authored host scripts: {authored}')
    # Plugins owns direct model acquisition. Stage its three authored inputs at
    # the application boundary, with no repository paths needed at runtime.
    plugins = source.parent / 'CinterForgePlugins'
    for name in MODEL_ACQUISITION_FILES:
        owner = plugins / name
        if not owner.is_file() or owner.is_symlink():
            raise FileNotFoundError(f'Missing Plugins model acquisition source: {owner}')
        target = destination / 'PluginsModelAcquisition' / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(owner, target)


def _environment_manifest(archive, target, arch):
    manifest = json.loads(archive.read('manifest.json'))
    inputs = manifest.get('inputs', {})
    if (manifest.get('schema') != 'cinterforge.python-environment.candidate.v1'
            or manifest.get('version') != '0.1.0' or manifest.get('profile') != 'CinterEnv'
            or inputs.get('platform') != target or inputs.get('arch') != arch):
        raise RuntimeError('Unexpected Server environment contract')
    files = manifest['files']
    names = archive.namelist()
    if len(names) != len(set(names)) or set(names) != set(files) | {'manifest.json'}:
        raise RuntimeError('Server environment inventory mismatch')
    folded = set()
    for name, receipt in sorted(files.items()):
        path = PurePosixPath(name)
        info = archive.getinfo(name)
        if (path.is_absolute() or not path.parts or path.parts[0] != 'python'
                or '..' in path.parts or '\\' in name or ':' in name or path.as_posix() != name
                or stat.S_IFMT(info.external_attr >> 16) not in (0, stat.S_IFREG)
                or (target == 'win' and name.casefold() in folded)):
            raise RuntimeError(f'Unsafe Server environment member: {name}')
        folded.add(name.casefold())
        if info.file_size != receipt['size'] or (info.external_attr >> 16) & 0o777 != receipt['mode']:
            raise RuntimeError(f'Server environment size/mode mismatch: {name}')
    entrypoint = manifest.get('entrypoint') or ('python/python.exe' if target == 'win' else 'python/bin/python')
    if entrypoint not in files:
        raise RuntimeError(f'Missing Server interpreter: {entrypoint}')
    return files, {
        'schema': 'cinterforge.desktop-card-service.v1', 'target': target, 'arch': arch,
        'interpreter': 'CardService/' + entrypoint,
        'entrypoint': 'CardService/Application/CinterCore.py',
    }


def _verified_environment(destination, files, launch):
    """Recover or reuse only an exact, verified staged environment."""
    from host.lifecycle.development import sha, ignored
    python = destination / 'python'
    receipt = destination / 'launch.json'
    if (destination.is_symlink() or python.is_symlink() or not python.is_dir()
            or receipt.is_symlink() or not receipt.is_file()):
        return False
    try:
        if json.loads(receipt.read_text(encoding='utf-8')) != launch:
            return False
    except (ValueError, UnicodeError):
        return False
    actual = set()
    for member in python.rglob('*'):
        if member.is_symlink():
            return False
        name = member.relative_to(destination).as_posix()
        if member.is_dir():
            continue
        if name not in files and any(ignored(part) for part in member.relative_to(python).parts):
            continue
        if not member.is_file() or name not in files:
            return False
        record = files[name]
        metadata = member.stat()
        if (metadata.st_size != record['size'] or stat.S_IMODE(metadata.st_mode) != record['mode']
                or sha(member) != record['sha256']):
            return False
        actual.add(name)
    return actual == set(files)


def _validate_transaction_root(scratch):
    if scratch.is_symlink() or (scratch.exists() and not scratch.is_dir()):
        raise RuntimeError(f'Unsafe Card service transaction directory: {scratch}')


def _cleanup_superseded_transactions(scratch):
    """Reconcile disposable, detached staging trees after a complete stage.

    The caller owns the exclusive developer lock and has either verified and
    refreshed the live environment, or committed a fully verified replacement.
    At that point Candidate and Previous are both superseded, even if a prior
    deletion left an empty transaction or macOS metadata. Before that point
    either tree might be the only usable installation; leave it untouched.
    """
    from host.lifecycle.development import cleanup_stage_transaction
    _validate_transaction_root(scratch)
    if not scratch.exists():
        return
    for transaction in sorted(scratch.glob('dev-stage-*')):
        if transaction.is_symlink() or not transaction.is_dir():
            raise RuntimeError(f'Unsafe Card service transaction: {transaction}')
        members = sorted(transaction.iterdir())
        for member in members:
            name = member.name
            if name in ('.DS_Store', '__MACOSX') or name.startswith('._'):
                continue
            if name not in ('Candidate', 'Previous') or member.is_symlink() or not member.is_dir():
                raise RuntimeError(f'Unexpected Card service transaction member: {member}; '
                                   f'transaction retained: {transaction}')
        names = ', '.join(p.name for p in members) or 'empty'
        print(f'[Card service] Removing superseded stage: {transaction} ({names})', flush=True)
        cleanup_stage_transaction(transaction)


def stage_card_service(builds: Path, target: str, arch: str, destination: Path, *, local_manifest: Path | None = None,
                       reuse_environment: bool = False) -> Path:
    if (target, arch) not in {('mac', 'arm64'), ('win', 'x64'), ('linux', 'x64')}:
        raise ValueError(f'Unsupported Card service target: {target}/{arch}')
    archive_path = (builds / 'Applications/CinterForgeServer/Staged/0.1.0/Environments'
                    / target / arch / 'CinterEnv.zip')
    if not archive_path.is_file():
        raise FileNotFoundError(f'Missing Server Stage CinterEnv: {archive_path}')
    source = Path(__file__).resolve().parents[3] / 'CinterForgeServer'
    if not (source / 'CinterCore.py').is_file():
        raise FileNotFoundError(f'Missing Server application source: {source}')
    from host.lifecycle.development import replace_tree
    scratch = builds / 'Intermediates/CinterForgeTerminal/CardServiceTransactions'
    _validate_transaction_root(scratch)
    # Source-only changes and interrupted post-commit cleanup must not force a
    # second extraction of the same verified Python environment.
    with zipfile.ZipFile(archive_path) as archive:
        files, launch = _environment_manifest(archive, target, arch)
    if reuse_environment and _verified_environment(destination, files, launch):
        print('[Card service] Reusing verified staged Python environment', flush=True)
        replace_tree(destination / 'Application', lambda stage: stage_card_application(source, stage))
        replace_tree(destination / 'Catalog', lambda stage: stage_card_catalog(builds, stage, local_manifest=local_manifest))
        _cleanup_superseded_transactions(scratch)
        return destination

    def populate(stage):
        stage.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            # Validate again at the point of extraction.
            actual_files, actual_launch = _environment_manifest(archive, target, arch)
            if actual_files != files or actual_launch != launch:
                raise RuntimeError(f'Server environment changed during staging: {archive_path}')
            for name, receipt in sorted(files.items()):
                path = PurePosixPath(name)
                info = archive.getinfo(name)
                output = stage.joinpath(*path.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as stream, output.open('wb') as writer:
                    shutil.copyfileobj(stream, writer)
                with output.open('rb') as stream:
                    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                if digest != receipt['sha256']:
                    raise RuntimeError(f'Server environment hash mismatch: {name}')
                output.chmod(receipt['mode'])
        stage_card_application(source, stage / 'Application')
        stage_card_catalog(builds, stage / 'Catalog', local_manifest=local_manifest)
        (stage / 'launch.json').write_text(json.dumps(launch, indent=2) + '\n', encoding='utf-8')
    # The old live path is never recursively deleted. Commit the verified
    # candidate by rename, then remove the detached previous tree.
    replace_tree(destination, populate, scratch=scratch)
    if reuse_environment:
        _cleanup_superseded_transactions(scratch)
    return destination

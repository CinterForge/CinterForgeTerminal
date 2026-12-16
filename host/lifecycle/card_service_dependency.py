"""Build-time composition of the Server-owned staged CinterEnv and application.

Never install dependencies at application launch. The Server environment archive
is already produced by the Server lifecycle; Terminal verifies it as a consumer.
"""
from __future__ import annotations

import hashlib
import json
from pathlib import Path, PurePosixPath
import shutil
import stat
import tempfile
import zipfile


def stage_card_catalog(builds: Path, destination: Path) -> None:
    """Consume the current Plugins products, never a retired DLC depot.

    Pack masters are listing faces, not purchased payloads. Use the full SVG
    generation report so retired JPEGs cannot become runtime templates.
    """
    builds = builds.resolve()
    generation = json.loads((builds / 'Templates/Manifest/template_generation_report.json').read_text(encoding='utf-8'))
    packs = json.loads((builds / 'Packs/Manifest/pack_dlc_manifest.json').read_text(encoding='utf-8'))
    manifest = builds / 'Packs/Manifest/plugins_distribution.json'
    if not manifest.is_file():
        raise RuntimeError('Publish or Setup Plugins before staging the Card service catalog')
    distribution = json.loads(manifest.read_text(encoding='utf-8'))
    if distribution.get('schema') != 'cinterforge.plugins.distribution.v2':
        raise RuntimeError('Card service requires the current Plugins distribution manifest')
    records = {row['path']: row for row in distribution['files']}
    svg_root = builds / 'Templates/SVG'
    if not svg_root.is_dir():
        raise FileNotFoundError(f'Missing canonical template source: {svg_root}')
    expected = {path.stem for path in svg_root.rglob('*.svg')
                if not any(part.startswith('.') or part == '__MACOSX'
                           for part in path.relative_to(svg_root).parts)}
    templates = generation['templates']
    if (not expected or len(templates) != len(expected)
            or {entry['template'] for entry in templates} != expected):
        raise RuntimeError('Card service requires the full current Plugins template generation report')
    if packs.get('schema') != 'cinterforge.pack_dlc_manifest.v1' or not packs.get('packs'):
        raise RuntimeError('Card service requires the current Plugins Pack manifest')

    def copy_face(source, folder, identity):
        if not identity or Path(identity).name != identity or identity.startswith('.'):
            raise ValueError(f'Invalid Card identity: {identity!r}')
        if (source.name != identity + '.jpg' or not source.is_file()
                or source.is_symlink() or not source.resolve().is_relative_to(builds)):
            raise RuntimeError(f'Missing or invalid generated Card: {source}')
        with source.open('rb') as stream:
            if stream.read(3) != b'\xff\xd8\xff':
                raise RuntimeError(f'Generated Card is not JPEG: {source}')
        relative = ('Templates/' if folder == 'BundledTemplates' else 'Catalog/' + folder + '/') + source.name
        record = records.get(relative)
        with source.open('rb') as stream:
            checksum = hashlib.file_digest(stream, 'sha256').hexdigest()
        if not record or record['bytes'] != source.stat().st_size or record['sha256'] != checksum:
            raise RuntimeError(f'Generated Card differs from published Plugins manifest: {source}')
        target = (destination.parent / 'PlugIns/Templates' if folder == 'BundledTemplates' else destination / folder) / source.name
        target.parent.mkdir(parents=True, exist_ok=True)
        if target.exists():
            raise RuntimeError(f'Duplicate generated Card: {identity}')
        shutil.copy2(source, target)

    for entry in templates:
        name = entry['template']
        if entry.get('status') not in ('generated', 'unchanged'):
            raise RuntimeError(f'Unsuccessful template generation: {name}')
        source = builds / 'Templates/Output' / (name + '.jpg')
        if Path(entry['output']).resolve() != source.resolve():
            raise RuntimeError(f'Unexpected template output: {entry["output"]}')
        copy_face(builds / 'Templates/Installers' / (name + '.jpg'), 'Templates', name)
        # Existing base templates remain bundled full Cards, separate from Catalog.
        copy_face(source, 'BundledTemplates', name)
    # The verified distribution also includes intentionally payload-free
    # products, unavailable content and independent raw-data installers.
    pack_faces = {Path(relative).stem for relative in records if relative.startswith('Catalog/Packs/')}
    if not {entry['content_id'] for entry in packs['packs']}.issubset(pack_faces):
        raise RuntimeError('Card service catalog is missing staged Pack faces')
    for identity in sorted(pack_faces):
        if not identity.startswith('PACK-'):
            raise RuntimeError(f'Invalid Pack content ID: {identity}')
        source = builds / 'Intermediates/Packs/PackMasters' / (identity + '.jpg')
        copy_face(source, 'Packs', identity)
    shutil.copy2(manifest, destination / 'cinterforge_catalog_metadata.json')
    print(f'[Card service] staged {len(templates)} canonical Cards and {len(pack_faces)} Pack listing faces')


def stage_card_service(builds: Path, target: str, arch: str, destination: Path) -> Path:
    if (target, arch) not in {('mac', 'arm64'), ('win', 'x64'), ('linux', 'x64')}:
        raise ValueError(f'Unsupported Card service target: {target}/{arch}')
    archive_path = (builds / 'Applications/CinterForgeServer/Staged/0.1.0/Environments'
                    / target / arch / 'CinterEnv.zip')
    if not archive_path.is_file():
        raise FileNotFoundError(f'Missing Server Stage CinterEnv: {archive_path}')
    source = Path(__file__).resolve().parents[3] / 'CinterForgeServer'
    if not (source / 'CinterCore.py').is_file():
        raise FileNotFoundError(f'Missing Server application source: {source}')
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='card-service-', dir=destination.parent) as temporary:
        stage = Path(temporary) / 'CardService'
        stage.mkdir()
        with zipfile.ZipFile(archive_path) as archive:
            manifest = json.loads(archive.read('manifest.json'))
            inputs = manifest.get('inputs', {})
            if (manifest.get('schema') != 'cinterforge.python-environment.candidate.v1'
                    or manifest.get('version') != '0.1.0' or manifest.get('profile') != 'CinterEnv'
                    or inputs.get('platform') != target or inputs.get('arch') != arch):
                raise RuntimeError(f'Unexpected Server environment contract: {archive_path}')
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
                output = stage.joinpath(*path.parts)
                output.parent.mkdir(parents=True, exist_ok=True)
                with archive.open(info) as stream, output.open('wb') as writer:
                    shutil.copyfileobj(stream, writer)
                with output.open('rb') as stream:
                    digest = hashlib.file_digest(stream, 'sha256').hexdigest()
                if digest != receipt['sha256']:
                    raise RuntimeError(f'Server environment hash mismatch: {name}')
                output.chmod(receipt['mode'])
            entrypoint = manifest.get('entrypoint') or ('python/python.exe' if target == 'win' else 'python/bin/python')
            if entrypoint not in files:
                raise RuntimeError(f'Missing Server interpreter: {entrypoint}')
        app = stage / 'Application'
        app.mkdir()
        shutil.copy2(source / 'CinterCore.py', app / 'CinterCore.py')
        for directory in ('cf', 'ServerSDK'):
            shutil.copytree(source / directory, app / directory, ignore=shutil.ignore_patterns(
                '.git', '.DS_Store', '._*', '__pycache__', '*.pyc', '.env', '.env.*', 'tests', '*.pem', '*.key'))
        stage_card_catalog(builds, stage / 'Catalog')
        (stage / 'launch.json').write_text(json.dumps({
            'schema': 'cinterforge.desktop-card-service.v1', 'target': target, 'arch': arch,
            'interpreter': 'CardService/' + entrypoint,
            'entrypoint': 'CardService/Application/CinterCore.py',
        }, indent=2) + '\n', encoding='utf-8')
        if destination.is_symlink():
            raise RuntimeError(f'Unsafe Card service stage destination: {destination}')
        if destination.exists():
            shutil.rmtree(destination)
        stage.rename(destination)
    return destination

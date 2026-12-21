"""Semantic Story workspace and private Website preview on the existing Code host."""
import hashlib
import json
from pathlib import Path
import subprocess

_WORKER = r"""
import json, sys
from contextlib import redirect_stdout
from pathlib import Path
from cf.ifserver.data.story_workspace import workspace_index, experience_card_choices, attach_experience_card
p = json.load(sys.stdin)
project = Path(p['project'])
if p['operation'] == 'story-workspace':
    print(json.dumps(workspace_index(project), ensure_ascii=True))
elif p['operation'] == 'story-experience-cards':
    with redirect_stdout(sys.stderr):
        result = {'cards': experience_card_choices(p['native_root'])}
    print(json.dumps(result, ensure_ascii=True))
elif p['operation'] == 'story-attach-experience-card':
    with redirect_stdout(sys.stderr):
        result = attach_experience_card(project, p['native_root'], p['group'], p['entity'], p['uci'])
    print(json.dumps(result, ensure_ascii=True))
elif p['operation'] == 'story-path-preview':
    from cf.ifserver.data.story_paths import story_path_preview
    print(json.dumps(story_path_preview(project, Path(p['source']), p['kind']), ensure_ascii=True))
else:
    from cf.ifserver.engine.source_topology import inform7_source_outline
    from cf.ifserver.engine.native_game import compile_native_profile
    from cf.ifserver.engine.visualization import build_source_story_site
    text = Path(p['source']).read_text('utf-8-sig')
    semantic = inform7_source_outline(text)
    profile = compile_native_profile(text, outline=semantic)
    result = build_source_story_site(project, semantic, profile, assets_root=p['assets'], preview_output=Path(p['output']))
    print(json.dumps(result, ensure_ascii=True))
"""


def story_workspace_operation(workspace, operation, body):
    from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
    from runtime.CinterForgePreview import open_preview
    project = workspace._current_story()
    if project is None:
        if operation == 'story-workspace':
            return {'current': None}
        raise ValueError('Open a Story project first')
    sources = [s for s in workspace._inform_sources(project)
               if not set(Path(s).parts) & {'Intermediates', 'Site', 'Game', 'Build', 'Index'}]
    if operation == 'story-website-preview' and body.get('group') == 'home' and body.get('entity') is None and (project / 'Site/index.html').is_file():
        return open_preview(workspace, project / 'Site/index.html', body.get('session'))
    launcher, server, env = runtime_if_context(_server_environment_root(workspace.writable_root), workspace.writable_root)
    payload = {'project': str(project), 'operation': operation}
    if operation in ('story-experience-cards', 'story-attach-experience-card'):
        from runtime.CinterForgePaths import application_root
        if body.get('project_key') != hashlib.sha256(str(project.resolve()).encode()).hexdigest():
            raise ValueError('The current Story changed; reopen its entity in Code')
        payload['native_root'] = str(application_root())
        if operation == 'story-attach-experience-card':
            if workspace.build_job and workspace.build_job.get('state') == 'running':
                raise ValueError('Finish the Story Build before attaching a reward Card')
            payload.update(group=body.get('group'), entity=body.get('entity'), uci=body.get('uci'))
    if operation in ('story-website-preview', 'story-path-preview'):
        selected = body.get('source')
        if selected not in sources:
            if len(sources) != 1 or selected:
                raise ValueError('Select one authored Inform source for the Story preview')
            selected = sources[0]
        payload['source'] = str(project / selected)
    if operation == 'story-path-preview':
        kind = body.get('kind')
        if kind not in ('walkthrough', 'validation'):
            raise ValueError('Invalid Story Path kind')
        payload['kind'] = kind
    if operation == 'story-website-preview':
        group, identity = body.get('group'), body.get('entity')
        if group not in ('home', 'people', 'places', 'things') or (identity is not None and (group == 'home' or not isinstance(identity, str))):
            raise ValueError('Invalid Story Website preview selection')
        output = workspace.writable_root / 'Intermediates/CinterForgeTerminal/StoryPreview' / hashlib.sha256(str(project).encode()).hexdigest() / 'Site'
        payload.update(source=str(project / selected), output=str(output), assets=str(workspace._asset_mount()) if workspace._asset_mount() else None)
    try:
        result = subprocess.run([str(launcher), '-B', '-c', _WORKER], cwd=server, env=env,
                                input=json.dumps(payload), capture_output=True, text=True, timeout=90, check=False)
    except subprocess.TimeoutExpired as exc:
        detail = exc.stderr or exc.stdout or b''
        if isinstance(detail, bytes):
            detail = detail.decode('utf-8', errors='replace')
        raise RuntimeError(f'{operation}: Story worker exceeded 90 seconds' +
                           (': ' + detail.strip()[-3000:] if detail.strip() else '')) from exc
    if result.returncode:
        raise RuntimeError('Story workspace: ' + (result.stderr or result.stdout).strip()[-3000:])
    data = json.loads(result.stdout)
    if operation == 'story-attach-experience-card' and not data.get('unchanged'):
        workspace.revision += 1
    if operation in ('story-path-preview', 'story-experience-cards', 'story-attach-experience-card'):
        return data
    if operation == 'story-workspace':
        return {'current': data, 'sources': ['/' + s for s in sources]}
    if identity is None:
        entry = 'index.html' if group == 'home' else group + '.html'
    else:
        entry = data['pages'].get(group, {}).get(identity)
        if entry is None:
            raise ValueError('Entity has no Website semantic binding: ' + identity)
    return open_preview(workspace, output / entry, body.get('session'), private_root=output)


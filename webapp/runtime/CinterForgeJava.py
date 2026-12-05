"""Terminal HTTP/session adapter for the verified CraftMaster Java runtime."""
from __future__ import annotations
import hashlib
import importlib.util
import json
import os
import re
import subprocess
import sys
from pathlib import Path


def _world_command_name(world: dict) -> str:
    """A single, human-facing name suitable for `bedrock <name>`.

    Java world exports follow CraftMaster's final parenthesized folder suffix.
    Bedrock level names are authoritative; their opaque folder IDs are not
    commands unless the caller explicitly supplies an existing ID.
    """
    raw = str(world.get('folder') if world.get('edition') == 'java' else world.get('name') or '')
    suffix = re.search(r'\(([^()]*)\)\s*$', raw)
    if suffix and suffix.group(1).strip():
        return suffix.group(1).strip()
    return str(world.get('name') or world.get('folder') or '').strip()


def scan_java_worlds(binary: Path, roots: list[Path]) -> list[dict]:
    """Use CraftMaster's existing native inventory without writing to saves."""
    worlds = []
    for root in roots:
        root = root.resolve(strict=True)
        scan = subprocess.run([str(binary), 'worlds', '--json', '--root', str(root)],
                              capture_output=True, text=True, timeout=90, check=False)
        if scan.returncode:
            raise RuntimeError('CraftMaster Java world scan failed: ' + scan.stderr[-1000:])
        data = json.loads(scan.stdout)
        if data.get('schema') != 'cinterforge.craftmaster.worlds.v1':
            raise RuntimeError('CraftMaster returned unexpected worlds inventory schema')
        for item in data.get('worlds', []):
            path = Path(item.get('path', ''))
            if (not path.is_dir() or path.is_symlink() or path.resolve().parent != root or
                    not (path / 'level.dat').is_file() or (path / 'db').is_dir()):
                continue
            world = {'name': item['name'], 'folder': path.name,
                     'path': str(path.resolve()), 'root': str(root),
                     'edition': 'java', 'dimensions': item.get('dimensions', {})}
            world['command_name'] = _world_command_name(world)
            world['id'] = hashlib.sha256(('java:' + world['path']).encode('utf-8')).hexdigest()[:24]
            worlds.append(world)
    return worlds


def java_saves_destination(home: Path, system: str) -> Path:
    """Native login account's Java save directory; no filesystem changes."""
    if system == 'mac':
        path = home / 'Library/Application Support/minecraft/saves'
    elif system == 'win':
        path = Path(os.environ.get('APPDATA', str(home / 'AppData/Roaming'))) / '.minecraft/saves'
    else:
        path = home / '.minecraft/saves'
    if path.is_symlink() or any(p.name.casefold() == 'builds' for p in (path.resolve(), *path.resolve().parents)):
        raise RuntimeError('Unsafe Java saves directory: ' + str(path))
    return path


def _verified_owner(data: Path):
    path = data / 'CinterForgeJava.py'
    manifest_path = data.parent / 'manifest.json'
    if path.is_symlink() or manifest_path.is_symlink() or not path.is_file():
        raise RuntimeError('Missing or linked CraftMaster Java runtime')
    manifest = json.loads(manifest_path.read_text('utf-8'))
    if (manifest.get('schema') != 'cinterforge.craftmaster.stage.v1' or
            hashlib.sha256(path.read_bytes()).hexdigest() != manifest.get('files', {}).get('data/CinterForgeJava.py')):
        raise RuntimeError('CraftMaster Java runtime checksum mismatch')
    spec = importlib.util.spec_from_file_location('_cinter_java_owner', path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def session_action(server, body):
    """Authorized HTTP action; the existing session owner launches a native PTY."""
    from runtime import CinterForgeSessions as sessions
    from runtime import CinterForgeSettings as settings
    if server.bedrock is None:
        raise RuntimeError('Minecraft save/server infrastructure unavailable: '+str(server.bedrock_error or 'not initialized'))
    action = body.get('action')
    if action not in ('status','select','install','serve','generate','stop'):
        raise ValueError('Unknown Java action')
    binary,data = server.bedrock._craftmaster_cli()
    owner = _verified_owner(data)
    cm = owner.provider(data)
    root = server.bedrock.root.parent / 'Java'
    selected_file = root/'CurrentWorld.json'
    if root.is_symlink() or selected_file.is_symlink():
        raise RuntimeError('Linked Java server state')
    def active():
        with server.sessions_lock:
            return [s for s in server.sessions.values() if getattr(s,'kind',None)=='java' and sessions._terminal_process_exit_code(s.process) is None]
    with server.bedrock_terminal_lock:
        live = active()
        selected = cm.json_read(selected_file).get('folder') if selected_file.is_file() else None
        if action == 'status':
            return {**owner.java_status(root,data),'worlds':server.bedrock.list_java_worlds(),'selected':selected,
                    'running':getattr(live[0],'java_action',None) if live else None}
        if action == 'stop':
            for item in live:
                item.close()
                with server.sessions_lock:
                    server.sessions.pop(item.id,None)
            return {'message':'Java Session stopped.'}
        if live:
            raise RuntimeError('A Java Session is already active; stop it first')
        world = None
        if action in ('serve','select'):
            name = body.get('name') or selected
            if not isinstance(name,str) or not name.strip():
                raise ValueError('Select a Java world first')
            record = server.bedrock.find_java_world(name)
            if record is None:
                raise ValueError('No matching local Java world: '+name)
            world = Path(record['path'])
            cm.json_write(selected_file,{'folder':world.name})
            if action=='select': return {'message':'Current Java World: '+world.name}
        elif action == 'generate':
            name = body.get('name')
            if not isinstance(name,str) or not name.strip() or name != name.strip() or len(name.encode('utf-8'))>200 or name in ('.','..','CinterForge') or any(c in name for c in '\\/:*?"<>|') or any(ord(c)<32 for c in name) or name.endswith('.'):
                raise ValueError('Invalid new Java world name')
            saves=server.bedrock._java_saves_destination()
            saves.mkdir(parents=True,exist_ok=True)
            world=saves.resolve()/name
            if world.exists(): raise ValueError('World already exists; generation never overwrites')
            size=body.get('size',1024)
            seed=body.get('seed','')
            if not isinstance(size,int) or size<1024 or size>16384 or size%1024 or not isinstance(seed,str) or len(seed)>128 or any(c in seed for c in '\r\n\\'):
                raise ValueError('Invalid Java generation size or seed')
        args=[sys.executable,'-B',str(data / 'CinterForgeJava.py'),action,'--binary',str(binary),'--data',str(data),'--root',str(root)]
        if world: args += ['--world',str(world)]
        if action=='generate': args += ['--size',str(size),'--seed',seed]
        projects_root=getattr(getattr(server,'code_workspace',None),'project_folder',None)
        if action=='serve' and projects_root is not None:
            args += ['--projects-root',str(projects_root)]
        cached = server.bedrock._java_saves_destination()/'CinterForge/ReferenceData/Java'/cm.JAVA_VERSION/f'minecraft_server_{cm.JAVA_VERSION}.jar'
        args += ['--cached-jar',str(cached)]
        with server.sessions_lock:
            if len(server.sessions)>=settings.MAX_SESSIONS: raise RuntimeError('Maximum terminal sessions reached')
            item=sessions.CinterForgeJavaTerminalSession(server.mutable_builds,server.system,80,24,url=server.origin,token=server.token,internal_token=server.cli_token,command=args,working_directory=settings.ASSETS,action=action)
            item.java_world_path = str(world.resolve()) if world is not None else None
            server.sessions[item.id]=item
        server.bedrock_terminal_requests.append({'id':item.id,'label':'Java','kind':'java','shell':'Java','platform':server.system})
        return {'terminal_session':item.id,'message':'Opened Java '+action+' Session.'}


def require_stopped_source(server, world):
    """Never read a Java save while the desktop's Java server is writing it."""
    from runtime import CinterForgeSessions as sessions
    source = str(Path(world['path']).resolve())
    with server.sessions_lock:
        if any(getattr(item, 'kind', None) == 'java'
               and getattr(item, 'java_world_path', None) == source
               and sessions._terminal_process_exit_code(item.process) is None
               for item in server.sessions.values()):
            raise RuntimeError('Stop Java for this world before updating it for Bedrock.')


def story_world_command(server, action, project, world):
    """Delegate the selected Story's world commands to existing CraftMaster owners.

    Terminal's remembered selection is only a convenience. The actual
    WorldDesign.json and StoryPacks.zip are required before launching or converting.
    """
    from runtime import CinterForgeSessions as sessions
    from runtime.CinterForgeCraftMasterMap import open_world_report
    if action == 'choose-attach':
        return open_world_report(server, project=project)
    if server.bedrock is None:
        raise RuntimeError('CraftMaster world infrastructure unavailable')
    with server.bedrock_terminal_lock:
        # Match the exact native save ID and path; never fall back to a name.
        record = server.bedrock.find_java_world(world['id'])
        if record is None or Path(record['path']) != Path(world['path']):
            raise ValueError('Attached Java save is unavailable; attach an existing local Java world')
        path = Path(record['path'])
        # If the real Admin Console owns the game processes, use its existing
        # management operations instead of starting a competing Terminal host.
        from runtime.CinterForgeCraftMasterMap import management_request
        inventory = management_request('/api/bedrock/report', optional=True)
        if action == 'reload-api':
            if inventory is None:
                return {'updated':False,'message':'Live SDK update requires the CraftMaster-managed Java owner'}
            return management_request('/api/craftmaster/manage/story-reload-api',
                                      {'world':record['id'],'project':str(project.resolve())})
        if inventory is not None:
            if action == 'attach':
                require_stopped_source(server, record)
                management_request('/api/craftmaster/manage/story-attach-world',
                                            {'id': record['id'], 'project': str(project)})
            else:
                binding = path / 'CinterForge/WorldDesign.json'
                pack = path / 'CinterForge/StoryPacks.zip'
                if (not binding.is_file() or not pack.is_file() or
                        any(p.is_symlink() for p in (binding, pack, binding.parent)) or
                        json.loads(binding.read_text('utf-8')).get('story_id') != project.name):
                    raise ValueError('World has no matching CraftMaster Story attachment; run story attach')
                if action == 'convert':
                    return management_request('/api/craftmaster/manage/convert', {'id': record['id']})
                if inventory.get('selected') != record['id']:
                    if action == 'stop-java':
                        raise RuntimeError('A different world is selected in CraftMaster.')
                    management_request('/api/craftmaster/manage/select', {'id': record['id']})
                edition = 'bedrock' if action == 'launch-bedrock' else 'java'
                if action not in ('launch-java', 'launch-bedrock', 'stop-java'):
                    raise ValueError('Unknown Story world action')
                result = management_request('/api/craftmaster/manage/' + ('stop' if action == 'stop-java' else 'start'),
                                            {'edition': edition, 'world': record['id']})
                if result.get('publication'):
                    raise RuntimeError('CraftMaster needs a publication choice. Use Start in its Admin Console.')
                return {'message': result.get('message') or 'CraftMaster server request completed.'}
        if action == 'attach' and inventory is None:
            require_stopped_source(server, record)
            _, data = server.bedrock._craftmaster_cli()
            entry = data / 'minecraft_data.py'
            manifest = json.loads((data.parent/'manifest.json').read_text('utf-8'))
            if (entry.is_symlink() or not entry.is_file() or
                    hashlib.sha256(entry.read_bytes()).hexdigest() != manifest.get('files', {}).get('data/minecraft_data.py')):
                raise RuntimeError('Packaged CraftMaster attach command failed verification; rebuild and stage CraftMaster')
            env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
            # The explicit Code project is authoritative, not a stale developer override.
            env.pop('CINTER_WORLD_PROJECT', None)
            env.pop('PYTHONPATH', None)
            try:
                result = subprocess.run([sys.executable, '-B', str(entry),
                                         'story', 'attach', str(project), str(path)],
                                        cwd=data, env=env, capture_output=True, text=True, timeout=120)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError('CraftMaster story attach timed out') from exc
            if result.returncode:
                raise RuntimeError('CraftMaster story attach failed: ' + (result.stderr or result.stdout).strip()[-2000:])
        binding = path / 'CinterForge/WorldDesign.json'
        pack = path / 'CinterForge/StoryPacks.zip'
        if (not binding.is_file() or not pack.is_file() or
                any(p.is_symlink() for p in (binding, pack, binding.parent)) or
                json.loads(binding.read_text('utf-8')).get('story_id') != project.name):
            raise ValueError('World has no matching CraftMaster Story attachment; run story attach')
        if action == 'attach':
            return {'message': 'Attached ' + project.name + ' to ' + record['name']}
        if action == 'launch-java':
            return session_action(server, {'action': 'serve', 'name': record['id']})
        if action == 'stop-java':
            with server.sessions_lock:
                live = [item for item in server.sessions.values() if getattr(item, 'kind', None) == 'java'
                        and sessions._terminal_process_exit_code(item.process) is None]
                if any(getattr(item, 'java_world_path', None) != str(path.resolve()) for item in live):
                    raise RuntimeError('A different Java world is running')
            return session_action(server, {'action': 'stop'})
        require_stopped_source(server, record)
        if action == 'convert':
            from runtime.CinterForgeCraftMasterMap import run_map_conversion
            return run_map_conversion(server, record['id'])
        if action == 'launch-bedrock':
            return sessions.open_bedrock_terminal(server, record['id'])
        raise ValueError('Unknown Story world action')

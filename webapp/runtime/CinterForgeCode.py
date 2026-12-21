"""CinterForgeCode — one authoritative Code-OSS workspace/file-access owner.

PURPOSE: Keep Code-OSS workspace selection, theme, persistent workspace state
and read/write/reveal operations separate from HTTP request dispatch.

CLASS: CinterForgeCodeWorkspace is instantiated by the one Python HTTP server.
METHODS: __init__ selects user Source/Documents and reloads saved state;
_select validates local folder or .code-workspace roots; persist saves selected
workspace and theme; details returns UI state; _path confines virtual paths
within selected roots; _host_path restricts host file access to workspace and
authorized Logs; _reveal_host_file delegates to the platform UI; operation
applies existing stat/read/write/directory/rename/delete/theming actions.

STARTUP: The HTTP owner explicitly provides platform name and writable root.
SHUTDOWN: Close owned Story build and dialogue preview subprocesses; changes are persisted only
when requested. The existing authenticated /host/code-workspace route remains
in the main service. No Code-OSS editor fork or new path authorization exists.
"""
from __future__ import annotations

from runtime.CinterForgePaths import application_root
import base64
import json
import os
import plistlib
from pathlib import Path
import re
import queue
import tempfile
import shutil
import subprocess
import sys
import threading
import uuid

# The preview runs the existing Server-owned Conversation in its verified native
# RuntimeEnv, not in the privileged Code-OSS workbench or a second JS engine.
# One process owns one real bot for the lifetime of the preview. JSON lines are
# a private pipe; no server port, networking, or game-state write is exposed.
_RIVE_PREVIEW_WORKER = r"""
import contextlib, json, sys
from pathlib import Path
from cf.ifserver.engine.conversation import Conversation
out = sys.stdout

def emit(value):
    print(json.dumps(value, ensure_ascii=True), file=out, flush=True)

try:
    with contextlib.redirect_stdout(sys.stderr):
        story_mode = len(sys.argv) == 5
        if story_mode:
            from cf.ifserver.engine.conversation import StoryConversation
        bot = (StoryConversation.from_project(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3],
                                              session_id=sys.argv[4], player_id='site-preview')
               if story_mode else Conversation(Path(sys.argv[1]), script=Path(sys.argv[2])))
        with bot:
            emit({'ready': True})
            for line in sys.stdin:
                try:
                    message = json.loads(line)['message']
                    emit({'reply': bot.reply(message) if story_mode else bot.reply('terminal-preview', message)})
                except Exception as exc:
                    emit({'error': str(exc)[:2000]})
except Exception as exc:
    emit({'error': str(exc)[:2000]})
"""


class _RivePreview:
    """Bounded private worker; only the authorized workspace owns its lifetime."""
    def __init__(self, launcher, server, env, root, text=None, *, project=None, character=None, session=None):
        self.process = None
        self.reader = None
        self.timer = None
        self.responses = queue.Queue()
        scratch = root / 'Intermediates/CinterForgeTerminal/DialoguePreview'
        scratch.mkdir(parents=True, exist_ok=True)
        try:
            with tempfile.TemporaryDirectory(prefix='DialoguePreview-', dir=scratch) as folder:
                if project is None:
                    script = Path(folder) / 'preview.rive'
                    script.write_text(text, encoding='utf-8')
                    arguments = [str(script)]
                else:
                    arguments = [str(project), character, session]
                self.process = subprocess.Popen(
                    [str(launcher), '-B', '-u', '-c', _RIVE_PREVIEW_WORKER,
                     str(server.parent / 'Tools/Dialogue'), *arguments],
                    cwd=server, env=env, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL, text=True, encoding='utf-8', bufsize=1)
                self.reader = threading.Thread(target=self._read, daemon=True)
                self.reader.start()
                if self._receive(60).get('ready') is not True:
                    raise RuntimeError('RiveScript preview did not initialize')
        except BaseException:
            self.close()
            raise

    def _read(self):
        try:
            for line in self.process.stdout:
                self.responses.put(line)
        finally:
            self.responses.put(None)

    def _receive(self, timeout):
        try:
            line = self.responses.get(timeout=timeout)
        except queue.Empty as exc:
            raise RuntimeError('RiveScript preview timed out; reset the conversation') from exc
        if line is None:
            raise RuntimeError('RiveScript preview exited; reset the conversation')
        result = json.loads(line)
        if 'error' in result:
            raise RuntimeError(result['error'])
        return result

    def reply(self, message):
        self.process.stdin.write(json.dumps({'message': message}) + '\n')
        self.process.stdin.flush()
        return self._receive(45)['reply']

    def close(self):
        if self.timer:
            self.timer.cancel()
            self.timer = None
        p = self.process
        if p is None:
            return
        if p.poll() is None:
            p.terminate()
            try:
                p.wait(timeout=2)
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=2)
        if self.reader is not None:
            self.reader.join(timeout=2)
        p.stdin.close()
        p.stdout.close()
        self.process = None


class CinterForgeCodeWorkspace:
    """The selected host folder or .code-workspace, mounted at cinterforge:/.

    A single-folder workspace maps the virtual root directly to that directory.
    Multi-root .code-workspace files expose each named folder below the virtual
    root, using the existing Code-OSS filesystem provider. Only explicit
    workspace selections can change the roots; file operations stay inside them.
    State belongs to the developer Builds or installed CinterForge root.
    """

    MAX_FILE_BYTES = 8 * 1024 * 1024
    SDK_MOUNT = "/@cinterforge-runtime-sdk"
    ASSET_MOUNT = "/@cinterforge-assets"
    WORKSPACE_CONFIG = "/@cinterforge-workspace.code-workspace"
    DOCUMENTATION_MOUNT = "/@cinterforge-documentation"
    USER_GUIDE = "01 - User Manual.md"
    DOCUMENTATION_PDF = "CinterForge Documentation.pdf"

    def __init__(self, writable_root: Path, *, system: str, documentation=None, documentation_pdf=None):
        self.system = system
        self.writable_root = writable_root.resolve()
        self.documentation = self._seed_documentation(documentation)
        self.documentation_pdf = Path(documentation_pdf) if documentation_pdf is not None else None
        self.build_job = None
        self.preferred_story_projects = {}
        self.lock = threading.RLock()
        self.rive_lock = threading.RLock()
        self.rive_previews = {}
        self.html_previews = {}
        self.rive_generation = 0
        self.state_file = writable_root / 'Settings/Terminal/workspace.json'
        self.home = self._user_home()
        default = self.home / 'Source'
        if not default.is_dir():
            default = self.home / 'Documents'
        if not default.is_dir():
            default = self.home
        self.default_workspace = default
        self.recent_stories = []
        self.project_folder = None
        self.assets_folder = None
        self.last_story = None
        self.lobby_seed = None
        self.world_bindings = {}
        # Injected by the HTTP owner; shell and menus share this dispatcher.
        self.story_world_command = None
        self.selection = default
        self.kind = 'folder'
        self.theme = 'dark'
        self.roots = [(default.name or 'Home', default)]
        # The Host attaches its existing root Logs directory after startup.
        # Logs are readable/revealable without adding them to the editor workspace.
        self.host_log_roots = []
        self.revision = 0
        if self.state_file.is_file() and not self.state_file.is_symlink():
            try:
                state = json.loads(self.state_file.read_text('utf-8'))
                self.theme = state.get('theme') if state.get('theme') in ('dark', 'light') else 'dark'
                from runtime.CinterForgeStoryFolders import folder
                for attr in ('project_folder', 'assets_folder'):
                    try:
                        if state.get(attr): setattr(self, attr, folder(state[attr]))
                    except (ValueError, OSError):
                        pass
                self.last_story = state.get('last_story')
                self.lobby_seed = state.get('lobby_seed')
                bindings = state.get('world_bindings', {})
                if isinstance(bindings, dict):
                    self.world_bindings = {key: value for key, value in bindings.items()
                                           if isinstance(key, str) and isinstance(value, dict)
                                           and all(isinstance(value.get(k), str) for k in ('name', 'path', 'id'))}
                if self.assets_folder:
                    os.environ['CINTERFORGE_ASSETS_ROOT'] = str(self.assets_folder)
                recent = state.get('recent_stories', [])
                if isinstance(recent, list):
                    self.recent_stories = list(dict.fromkeys(str(p) for p in recent if isinstance(p, str)))[:5]
                self._select(str(state['path']), str(state.get('kind', 'folder')))
            except (ValueError, OSError, KeyError, TypeError):
                # A stale/moved workspace must not keep the editor from starting.
                self.selection = default
                self.kind = 'folder'
                self.roots = [(default.name or 'Home', default)]

        if self.project_folder is not None:
            try:
                if self._folders_ready() and self._sync_lobby(self.assets_folder, self.project_folder):
                    self.persist()
                from runtime.CinterForgeRuntimeSDK import retire_legacy_copy
                retire_legacy_copy(self.project_folder)
            except (OSError, ValueError) as error:
                print('Legacy RuntimeSDK cleanup failed: ' + str(error), flush=True)

    @staticmethod
    def _user_home() -> Path:
        provided = os.environ.get('CINTER_USER_HOME')
        if provided:
            return Path(provided).expanduser().resolve()
        if os.name == 'nt':
            return Path(os.environ.get('USERPROFILE') or Path.home()).resolve()
        try:
            import pwd
            return Path(pwd.getpwuid(os.getuid()).pw_dir).resolve()
        except (ImportError, KeyError, OSError):
            return Path.home().resolve()

    def _select(self, raw: str, kind: str) -> None:
        if kind not in ('folder', 'workspace') or not raw or '\x00' in raw:
            raise ValueError('Open an existing folder or .code-workspace file')
        candidate = Path(raw).expanduser()
        if not candidate.is_absolute():
            raise ValueError('Provide an absolute host filesystem path')
        candidate = candidate.resolve(strict=True)
        if kind == 'folder':
            if not candidate.is_dir():
                raise ValueError('Selected folder does not exist')
            roots = [(candidate.name or 'Home', candidate)]
        else:
            if not candidate.is_file() or candidate.suffix != '.code-workspace':
                raise ValueError('Select an existing .code-workspace file')
            if candidate.stat().st_size > 256 * 1024:
                raise ValueError('Workspace definition is too large')
            workspace = json.loads(candidate.read_text('utf-8'))
            folders = workspace.get('folders')
            if not isinstance(folders, list) or not 1 <= len(folders) <= 32:
                raise ValueError('Workspace must contain 1–32 local folders')
            roots = []
            used = set()
            for folder in folders:
                if not isinstance(folder, dict) or not isinstance(folder.get('path'), str):
                    raise ValueError('Workspace must contain local path folders')
                target = Path(folder['path']).expanduser()
                if not target.is_absolute():
                    target = candidate.parent / target
                target = target.resolve(strict=True)
                if not target.is_dir():
                    raise ValueError('Workspace folder does not exist: ' + str(target))
                label = folder.get('name') or target.name
                if not isinstance(label, str) or not label or '/' in label or '\\' in label or label in ('.', '..') or label in used:
                    raise ValueError('Workspace folder names must be unique and path-safe')
                used.add(label)
                roots.append((label, target))
        if (candidate, kind, roots) != (self.selection, self.kind, self.roots):
            self.html_previews.clear()
            self._close_rive_previews()
        self.selection, self.kind, self.roots = candidate, kind, roots
        if kind == 'folder' and self._is_story(candidate):
            self.last_story = str(candidate)
            self.recent_stories = list(dict.fromkeys([str(candidate), *self.recent_stories]))[:5]
        self.revision += 1

    def persist(self) -> None:
        self.state_file.parent.mkdir(parents=True, exist_ok=True)
        if self.state_file.is_symlink():
            raise ValueError('Unsafe Code-OSS state file')
        pending = self.state_file.with_name('workspace-' + uuid.uuid4().hex + '.tmp')
        try:
            pending.write_text(json.dumps({'path': str(self.selection), 'kind': self.kind,
                                           'theme': self.theme, 'recent_stories': self.recent_stories,
                                           'project_folder': str(self.project_folder) if self.project_folder else None,
                                           'assets_folder': str(self.assets_folder) if self.assets_folder else None,
                                           'last_story': self.last_story, 'lobby_seed': self.lobby_seed, 'world_bindings': self.world_bindings}, indent=2) + '\n', 'utf-8')
            os.replace(pending, self.state_file)
        finally:
            pending.unlink(missing_ok=True)

    def _asset_mount(self):
        if self.kind == 'folder' and self._folders_ready() and (
                self._current_story() is not None or self.selection == self.project_folder):
            return self.assets_folder.resolve()
        return None

    def _sdk_mount(self):
        if self._asset_mount() and self.selection != self.project_folder:
            from runtime.CinterForgeRuntimeSDK import release_root
            try:
                return release_root().resolve()
            except (OSError, ValueError, RuntimeError):
                return None
        return None

    def _seed_documentation(self, source):
        """Mount the shipped Markdown directly; do not create edition copies."""
        if source is None:
            return None
        source = Path(source).resolve()
        if not source.is_dir():
            return None
        return source

    def _publish_documentation_pdf(self, projects):
        """Refresh the generated product handbook in the authorized Projects root."""
        if self.documentation_pdf is None:
            return
        source = self.documentation_pdf
        target = Path(projects) / self.DOCUMENTATION_PDF
        if any(p.is_symlink() for p in (source, target, *target.parents)):
            raise ValueError('Unsafe documentation PDF path: ' + str(target))
        if not source.is_file():
            raise FileNotFoundError('Packaged documentation PDF is missing: ' + str(source))
        if source.resolve() == target.resolve():
            return
        data = source.read_bytes()
        if not data.startswith(b'%PDF-'):
            raise ValueError('Invalid packaged documentation PDF: ' + str(source))
        if target.is_file() and target.read_bytes() == data:
            return
        with tempfile.TemporaryDirectory(prefix='DocumentationPDF-', dir=target.parent) as scratch:
            pending = Path(scratch) / self.DOCUMENTATION_PDF
            pending.write_bytes(data)
            os.replace(pending, target)

    def _refresh_documentation_pdf(self, projects):
        # The handbook is optional to Story authoring. Do not let an absent,
        # corrupt or unwritable generated PDF prevent the user choosing folders.
        # Keep the existing strict copy/path checks and report the real error.
        try:
            self._publish_documentation_pdf(projects)
        except (OSError, ValueError) as error:
            print('Documentation PDF unavailable; continuing with Story folders: '
                  + str(error), flush=True)

    def _documentation_mount(self):
        return self.documentation if self.documentation and self.documentation.is_dir() else None

    def _workspace_folders(self):
        folders = [{'uri': 'cinterforge:/', 'name': self.roots[0][0] if self.kind == 'folder' else self.selection.stem}]
        if self._sdk_mount():
            folders.append({'uri': 'cinterforge:' + self.SDK_MOUNT, 'name': 'RuntimeSDK'})
        if self._asset_mount():
            folders.append({'uri': 'cinterforge:' + self.ASSET_MOUNT, 'name': 'Assets'})
        if self._documentation_mount():
            folders.append({'uri': 'cinterforge:' + self.DOCUMENTATION_MOUNT, 'name': 'Documentation'})
        return folders

    def details(self) -> dict:
        with self.lock:
            return {'kind': 'terminal', 'platform': self.system,
                    'workspace_kind': self.kind, 'path': str(self.selection),
                    'folders': [{'name': name, 'path': str(path)} for name, path in self.roots],
                    'cwd': str(self.roots[0][1]), 'theme': self.theme,
                    'runtime_sdk_mount': self.SDK_MOUNT if self._sdk_mount() else None,
                    'assets_mount': self.ASSET_MOUNT if self._asset_mount() else None,
                    'workspace_config': self.WORKSPACE_CONFIG if self._asset_mount() or self._documentation_mount() else None,
                    'documentation_mount': self.DOCUMENTATION_MOUNT if self._documentation_mount() else None,
                    'user_guide': self.DOCUMENTATION_MOUNT + '/' + self.USER_GUIDE
                    if self._documentation_mount() and (self.documentation / self.USER_GUIDE).is_file() else None}

    def _path(self, uri_path: str) -> Path | None:
        if not isinstance(uri_path, str) or not uri_path.startswith('/') or '\x00' in uri_path:
            raise ValueError('Invalid Code-OSS workspace path')
        segments = uri_path.split('/')[1:]
        if any(part in ('.', '..') or '\\' in part for part in segments):
            raise ValueError('Unsafe workspace traversal')
        assets = self._asset_mount()
        documentation = self._documentation_mount()
        sdk = self._sdk_mount()
        if sdk and segments and segments[0] == self.SDK_MOUNT[1:]:
            root, rest = sdk, segments[1:]
        elif documentation and segments and segments[0] == self.DOCUMENTATION_MOUNT[1:]:
            root, rest = documentation, segments[1:]
        elif assets and segments and segments[0] == self.ASSET_MOUNT[1:]:
            root, rest = assets, segments[1:]
        elif self.kind == 'folder':
            root, rest = self.roots[0][1], segments
        else:
            if not segments or not segments[0]:
                return None  # The virtual multi-root directory itself.
            matched = next((root for name, root in self.roots if name == segments[0]), None)
            if matched is None:
                raise FileNotFoundError('No such workspace root')
            root, rest = matched, segments[1:]
        target = root.joinpath(*rest).resolve()
        if not target.is_relative_to(root):
            raise PermissionError('File is outside the selected workspace')
        return target

    def _host_path(self, raw: str) -> Path:
        """Resolve host files only inside the selected workspace or existing Logs roots.

        The browser's cinterforge-host: URI names an actual host path. Do not
        treat that virtual URL as permission to read files outside these roots.
        """
        if not isinstance(raw, str) or not raw or '\x00' in raw:
            raise ValueError('Invalid host file path')
        if os.name == 'nt' and re.match(r'^/[A-Za-z]:/', raw):
            raw = raw[1:]
        candidate = Path(raw)
        if not candidate.is_absolute():
            raise ValueError('Host file path must be absolute')
        target = candidate.resolve(strict=True)
        roots = [root for _, root in self.roots] + self.host_log_roots + [root for root in (self._asset_mount(), self._sdk_mount()) if root]
        if not any(target.is_relative_to(root.resolve()) for root in roots):
            raise PermissionError('Host file is outside the workspace and Logs')
        return target

    @staticmethod
    def _reveal_host_file(path: Path) -> None:
        """Show the actual host folder, selecting files when the OS supports it."""
        if sys.platform == 'darwin':
            command = ['open', str(path)] if path.is_dir() else ['open', '-R', str(path)]
        elif os.name == 'nt':
            command = (['explorer.exe', str(path)] if path.is_dir()
                       else ['explorer.exe', '/select,', str(path)])
        else:
            command = ['xdg-open', str(path if path.is_dir() else path.parent)]
        subprocess.Popen(command, stdin=subprocess.DEVNULL,
                         stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def story_catalog(self):
        from runtime.CinterForgeState import _if_catalog
        with self.lock:
            return _if_catalog(self.writable_root, [root for _, root in self.roots] + ([self.project_folder] if self.project_folder else []),
                               self.preferred_story_projects.values())

    @staticmethod
    def _is_story(path: Path) -> bool:
        return bool(re.fullmatch(r'STORY-[A-Za-z0-9][A-Za-z0-9_-]*', path.name) and
                    path.is_dir() and not path.is_symlink())

    @staticmethod
    def _inform_sources(project):
        """All real Inform 7 source files, regardless of name or folder depth."""
        from runtime.CinterForgeStoryFolders import debris
        sources = []
        source_root = project / 'Source/Code' if (project / 'Source/Story').is_dir() else project
        for root, dirs, files in os.walk(source_root, followlinks=False):
            root = Path(root)
            dirs[:] = sorted(name for name in dirs if not debris(name) and name not in ('Build', 'Index', 'Intermediates') and not (root/name).is_symlink())
            sources.extend(root/name for name in files if not debris(name) and
                           Path(name).suffix.casefold() == '.ni' and not (root/name).is_symlink()
                           and (root/name).is_file())
        return sorted(p.relative_to(project).as_posix() for p in sources)

    def _current_story(self):
        return self.selection if (self.kind == 'folder' and self._is_story(self.selection) and
                                  (self.project_folder is None or self.selection.parent == self.project_folder)) else None

    @staticmethod
    def _story_info(path):
        return {'name': path.name[6:].replace('-', ' '), 'path': str(path)}

    def _recent_projects(self):
        return [Path(raw) for raw in self.recent_stories if self._is_story(Path(raw)) and
                (self.project_folder is None or Path(raw).parent == self.project_folder)]

    def _folders_ready(self):
        from runtime.CinterForgeStoryFolders import folder
        try:
            return bool(self.project_folder and self.assets_folder and
                        folder(str(self.project_folder)) and folder(str(self.assets_folder)))
        except (OSError, ValueError):
            return False

    def _sync_lobby(self, assets, projects):
        from runtime.CinterForgeStoryFolders import LOBBY, install_lobby, lobby_asset_members, lobby_revision
        destination = projects / LOBBY
        if destination.exists() or destination.is_symlink():
            if not destination.is_dir() or destination.is_symlink():
                raise ValueError('Unsafe existing Lobby: '+str(destination))
            return []
        members = lobby_asset_members(assets)
        receipt = {'assets': str(assets), 'projects': str(projects), 'revision': lobby_revision(members)}
        installed = install_lobby(assets, projects, members=members)
        self.lobby_seed = receipt
        self.revision += 1
        return installed

    def _set_story_folder(self, group, raw):
        from runtime.CinterForgeStoryFolders import folder
        if group not in ('projects', 'assets'):
            raise ValueError('Usage: story folders projects|assets [path]')
        selected = folder(raw)
        other = self.assets_folder if group == 'projects' else self.project_folder
        if other and (selected == other or selected.is_relative_to(other) or other.is_relative_to(selected)):
            raise ValueError('Choose separate, non-nested Projects and Assets folders')
        changed_workspace = False
        installed = []
        if group == 'projects':
            self._refresh_documentation_pdf(selected)
            if self.assets_folder is not None:
                installed = self._sync_lobby(self.assets_folder, selected)
            previous = self.project_folder
            self.project_folder = selected
            if previous != selected and self.selection.parent != selected:
                self._select(str(self.default_workspace), 'folder')
                changed_workspace = previous is not None
        else:
            if self.project_folder is not None:
                installed = self._sync_lobby(selected, self.project_folder)
            changed_workspace = self.assets_folder != selected and self._current_story() is not None
            self.assets_folder = selected
            os.environ['CINTERFORGE_ASSETS_ROOT'] = str(selected)
            self.revision += 1
        self.persist()
        return {**self._story_state(), 'installed': installed, **({'workspace_action':'close' if group == 'projects' else 'reload'} if changed_workspace else {})}

    def _seed_runtime_sdk(self, project):
        project = Path(project)
        data = project/'Data'
        scripts = project / ('Source/Code/JavaScript' if (project / 'Source/Story').is_dir() else 'Source/JavaScript')
        if not data.is_dir() or any(p.is_symlink() for p in (data,*data.parents)):
            return
        if any(p.is_symlink() for p in (scripts, scripts.parent, data/'Scripts')):
            raise ValueError('Linked Story JavaScript folder')
        # Migrate the former SDK source roots, not website or native pack scripts.
        # Never replace an edited file in either location. Preflight all collisions
        # before moving any source. A failed unlink can be retried safely.
        legacy = [(p, Path(p.name)) for p in data.glob('*.js')]
        if (data/'Scripts').is_dir():
            legacy += [(p, p.relative_to(data/'Scripts')) for p in (data/'Scripts').rglob('*.js')]
        moves = []
        destinations = {}
        for source, relative in sorted(legacy):
            if any(part.startswith('.') or part == '__MACOSX' for part in relative.parts):
                continue
            destination = scripts/relative
            if (not source.is_file() or any(p.is_symlink() for p in (source, *source.parents, destination, *destination.parents))):
                raise ValueError('Unsafe Story JavaScript migration: ' + str(source))
            key = relative.as_posix().casefold()
            if key in destinations and destinations[key] != destination:
                raise ValueError('Conflicting Story JavaScript paths: ' + str(relative))
            if key in destinations:
                prior = next(p for p, d in moves if d == destination)
                if prior.read_bytes() != source.read_bytes():
                    raise ValueError('Conflicting legacy Story JavaScript: ' + str(relative))
            destinations[key] = destination
            if destination.exists() and (not destination.is_file() or destination.read_bytes() != source.read_bytes()):
                raise ValueError('Conflicting Story JavaScript; reconcile both copies: ' + str(relative))
            moves.append((source, destination))
        scripts.mkdir(parents=True, exist_ok=True)
        for source, destination in moves:
            destination.parent.mkdir(parents=True, exist_ok=True)
            if not destination.exists():
                os.link(source, destination)  # Atomic exclusive creation, preserves bytes and mode.
            if source.read_bytes() != destination.read_bytes():
                raise ValueError('Story JavaScript changed during migration: ' + str(source))
            source.unlink()

    def _prepare_code(self):
        from runtime.CinterForgeStoryFolders import LOBBY
        if not self._folders_ready():
            return self._story_state()
        self._refresh_documentation_pdf(self.project_folder)
        # Seed from the configured distribution, never an older installed Stage.
        installed = self._sync_lobby(self.assets_folder, self.project_folder)
        from runtime.CinterForgeRuntimeSDK import retire_legacy_copy
        retire_legacy_copy(self.project_folder)
        projects = self._story_projects()
        current = self._current_story()
        remembered = Path(self.last_story) if self.last_story else None
        if current not in projects:
            current = remembered if remembered in projects else next((p for p in projects if p.name == LOBBY), None)
            current = current or (projects[0] if projects else None)
        if current is not None:self._seed_runtime_sdk(current)
        if current is not None and self.selection != current:
            self._select(str(current), 'folder')
            self.persist()
        elif current is None and self.selection != self.project_folder:
            self._select(str(self.project_folder), 'folder')
            self.persist()
        elif installed:
            self.persist()
        return {**self._story_state(), 'installed': installed}

    def _story_state(self):
        current = self._current_story()
        return {'folders_ready': self._folders_ready(),
                'project_folder': str(self.project_folder) if self.project_folder and self.project_folder.is_dir() else None,
                'assets_folder': str(self.assets_folder) if self.assets_folder and self.assets_folder.is_dir() else None,
                'current': self._story_info(current) if current and self._folders_ready() else None,
                'can_build': bool(current and self._folders_ready() and self._inform_sources(current)),
                'can_publish': bool(current and self._folders_ready() and (current/'Site/site-manifest.json').is_file()),
                'bound_world': self.world_bindings.get(str(current)) if current and self._folders_ready() else None,
                'recent': [self._story_info(p) for p in self._recent_projects()][:5],
                'projects': [self._story_info(p) for p in self._story_projects()]}

    def _open_story(self, query):
        if not isinstance(query, str) or not query.strip() or '\x00' in query:
            raise ValueError('Select a Story project name or absolute project folder')
        candidate = Path(query).expanduser()
        if candidate.is_absolute():
            if candidate.is_symlink():
                raise ValueError('Select a real Story project folder')
            project = candidate.resolve(strict=True)
            if not self._is_story(project) or (self.project_folder and project.parent != self.project_folder):
                raise ValueError('Not a Story project: ' + str(project))
        else:
            query = query.casefold()
            from runtime.CinterForgeState import _if_project_command
            matches = [p for p in self._story_projects() if query in (
                p.name.casefold(), p.name[6:].casefold(), p.name[6:].replace('-', ' ').casefold(), _if_project_command(p.name))]
            if len(matches) != 1:
                raise ValueError('Choose one existing Story project (use its absolute path if names are ambiguous)')
            project = matches[0]
        self._seed_runtime_sdk(project)
        changed = self.selection != project or self.kind != 'folder'
        self._select(str(project), 'folder')
        self.persist()
        return {'workspace_action': 'reload' if changed else 'open', **self._story_state()}

    def _new_story(self, name):
        """Create a minimal editable project using the existing Story format."""
        name = name.strip()
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9 _-]{0,79}', name):
            raise ValueError('Use a Story name of 1–80 letters, numbers, spaces, hyphens or underscores')
        slug = re.sub(r'[ _-]+', '-', name).rstrip('-')
        project = self.project_folder / ('STORY-' + slug)
        def exists():
            return any(p.name.casefold() == project.name.casefold() for p in self.project_folder.iterdir())
        if exists():
            raise FileExistsError('Story already exists: ' + project.name)
        # A New menu action may precede the first visit to Code. Complete the
        # same offline onboarding before writing to a previously empty library.
        self._prepare_code()
        if exists():
            raise FileExistsError('Story already exists: ' + project.name)
        title = name
        from runtime.CinterForgeState import _if_project_command
        data = {'world.json': {'schema': 'cinterforge.craftu.entity-data.v1',
                        'story_id': 'STORY-Lets-All-Go-to-the-Lobby',
                        'maximum_score': 5,
                        'start_location_id': 'lobby',
                        'initial_emerald_balance': 0,
                        'coordinate_convention': 'X east, Y north, Z up. One unit per Minecraft block. '
                                                 'Minecraft/glTF = [IF X, IF Z, -IF Y], plus placement origin.',
                        'initial_score': 1,
                        'minecraft': {'preset': 'flat',
                                      'gamemode': 'creative',
                                      'difficulty': 'peaceful',
                                      'generate_structures': False,
                                      'daylight_cycle': False,
                                      'weather_cycle': False,
                                      'mob_spawning': False,
                                      'time': 'day',
                                      'weather': 'clear',
                                      'spawn_anchor': [0, 1, 3]}},
         'people.json': [{'id': 'popcorn-vendor',
                          'name': 'Popcorn Vendor',
                          'description': 'Sells fresh popcorn for one gold coin.',
                          'initial_location_id': 'lobby',
                          'portrait': 'UI/WebsiteTheme/media/vendor.svg',
                          'portrait_placeholder': True,
                          'dialogue': 'Code/Dialogue/Characters/popcorn-vendor.rive',
                          'workstation_id': 'workstation',
                          'merchandise_ids': ['popcorn'],
                          'minecraft_id': 'minecraft:villager',
                          'card': {'points': 1, 'trigger': 'meet'}}],
         'places.json': [{'id': 'lobby',
                          'name': 'Lobby',
                          'kind': 'room',
                          'description': 'A three-by-three oak plank platform with a popcorn workstation.',
                          'connections': {},
                          'image': 'UI/WebsiteTheme/media/lobby.svg',
                          'card': {'points': 1, 'trigger': 'discover'}}],
         'things.json': [{'id': 'gold-coin',
                          'entity': 'Media/Things/gold-coin/entity.json',
                          'initial_owner_id': 'player',
                          'card': {'points': 1, 'trigger': 'possess'}},
                         {'id': 'popcorn',
                          'entity': 'Media/Things/popcorn/entity.json',
                          'initial_owner_id': 'popcorn-vendor',
                          'price': 1,
                          'currency': 'gold coin',
                          'card': {'points': 1, 'trigger': 'possess'},
                          'seller_id': 'popcorn-vendor',
                          'quantity': 1,
                          'product-key': 'popcorn',
                          'currency_id': 'gold-coin'},
                         {'id': 'workstation',
                          'name': 'Workstation',
                          'kind': 'workstation',
                          'description': 'The Popcorn Vendor’s concession workstation.',
                          'initial_location_id': 'lobby',
                          'assigned_worker_id': 'popcorn-vendor',
                          'image': 'UI/WebsiteTheme/media/workstation.svg',
                          'card': {'points': 1, 'trigger': 'discover'}}],
         'layout.json': {'schema': 'cinterforge.world.layout.v2',
                         'coordinate_convention': 'Minecraft X east, Y up, Z south',
                         'overall_xz': [-2, -2, 2, 3],
                         'land_xz': [-1, -1, 1, 1],
                         'construction': {'steps': [{'fill': 'platform'}, 'places', 'things', 'people'],
                                          'fills': {'platform': [{'from': [-1, 1, -1],
                                                                  'to': [1, 1, 1],
                                                                  'block': 'oak_planks'}]},
                                          'grids': {}},
                         'places': {'lobby': {'anchor': [0, 2, 0], 'bounds_xz': [-1, -1, 1, 1]}},
                         'people': {'popcorn-vendor': {'anchor': [0, 2, -1], 'facing': 'south'}},
                         'things': {'workstation': {'anchor': [0, 2, 0],
                                                    'object': 'cinter:workstation',
                                                    'facing': 'south'},
                                    'lobby-sign': {'anchor': [0, 1, 2],
                                                   'object': 'minecraft:oak_sign',
                                                   'lines': ['Lobby', '', '', ''],
                                                   'sign_rotation': 0},
                                    'collection-box': {'anchor': [1, 2, 0], 'object': 'cinter:collection'}}},
         'map.json': {'schema': 'cinterforge.ifplayer.story-map-overrides.v1',
                      'story': 'story-lets-all-go-to-the-lobby',
                      'rooms': {'lobby': {'location_id': 'lobby', 'name': 'Lobby', 'localXYZ': [0, 0, 0]}},
                      'groups': {}},
         'walkthrough.json': ['discover lobby', 'examine workstation', 'talk to vendor', 'give coin to vendor'],
         'validation.json': {'schema': 'cinterforge.if.authored-solution.v1',
                             'source': 'Source/Story/walkthrough.json',
                             'expected_commands': 4,
                             'expected_score': 5,
                             'random_seed': 1,
                             'completion_markers': ['You win!']},
         'website.json': {'title': 'Lets All Go to the Lobby',
                          'home': {'heading': 'Lets All Go to the Lobby',
                                   'description': 'Collect five People, Places and Things Cards to win the '
                                                  'Story Card.'},
                          'labels': {'people': 'People', 'places': 'Places', 'things': 'Things'},
                          'logo': 'UI/WebsiteTheme/media/logo.svg',
                          'icon': 'UI/WebsiteTheme/media/logo.svg',
                          'preview_image': '',
                          'audio': 'Media/Sounds/Welcome.mp3',
                          'cards': {'enabled': True, 'completion_reward': True}}}
        data['world.json']['story_id'] = project.name
        source_entry = Path('Source/Code') / (title + '.inform') / 'Source' / 'story.ni'
        data['world.json']['source'] = source_entry.as_posix()
        data['world.json']['currency'] = {'name':'Gold Coin','icon':'UI/WebsiteTheme/media/coin.png','exchange_rate':1}
        data['map.json']['story'] = _if_project_command(project.name)
        data['website.json']['title'] = title
        data['website.json']['home']['heading'] = title
        # Exclusive directory creation: never replace an existing Story.
        project.mkdir()
        written, directories = [], []
        try:
            for child in ('Source', 'Source/Code', 'Source/Media', 'Source/Minecraft', 'Source/Story', 'Source/UI'):
                directory = project / child
                directory.mkdir()
                directories.append(directory)
            source = project / source_entry
            bundle = source.parent.parent
            for directory in (bundle, source.parent):
                directory.mkdir()
                directories.append(directory)
            # Inform desktop reads this standard project metadata. Keep the
            # authoritative source inside the bundle; no loose duplicate.
            settings = {'IFBasicInformSettings': {}, 'IFCompilerOptions': {}, 'IFCompilerVersionSettings': {}, 'IFI7OutputSettings': {'IFSettingCreateBlorb': True}, 'IFLibrarySettings': {'IFSettingLibraryToUse': 'Natural'}, 'IFMiscSettings': {'IFSettingInfix': False}, 'IFOutputSettings': {'IFSettingZCodeVersion': 256}, 'IFRandomSettings': {}}
            for path, payload in ((bundle/'uuid.txt', str(uuid.uuid4()).upper().encode('ascii')),
                                  (bundle/'Settings.plist', plistlib.dumps(settings))):
                with path.open('xb') as out:
                    written.append(path)
                    out.write(payload)
            with source.open('x', encoding='utf-8') as out:
                written.append(source)
                out.write(f'"{title}" by CinterForge\n'
                          '\n'
                          'Volume 1 - Definitions\n'
                          '\n'
                          'Use scoring.\n'
                          'The maximum score is 5.\n'
                          'A room has a text called location-key.\n'
                          'A person has a text called character-key.\n'
                          'A thing has a text called thing-key.\n'
                          'An object can be credited or uncredited. An object is usually uncredited.\n'
                          '\n'
                          'Volume 2 - Places\n'
                          '\n'
                          'The Lobby is a room.\n'
                          'The location-key of the Lobby is "lobby".\n'
                          'The description of the Lobby is "A small wooden platform holds a popcorn workstation. A sign reads Lobby.".\n'
                          'The player is in the Lobby.\n'
                          '\n'
                          'Volume 3 - People\n'
                          '\n'
                          'The vendor is a person in the Lobby.\n'
                          'The character-key of the vendor is "popcorn-vendor".\n'
                          'The printed name of the vendor is "Popcorn Vendor".\n'
                          'Understand "popcorn vendor" as the vendor.\n'
                          '\n'
                          'Volume 4 - Things\n'
                          '\n'
                          'The gold coin is a thing carried by the player.\n'
                          'The thing-key of the gold coin is "gold-coin".\n'
                          'Understand "coin" as the gold coin.\n'
                          'The popcorn is a thing carried by the vendor.\n'
                          'The thing-key of the popcorn is "popcorn".\n'
                          'The workstation is a thing in the Lobby.\n'
                          'The thing-key of the workstation is "workstation".\n'
                          'The workstation is fixed in place.\n'
                          'The description of the workstation is "The vendor\'s popcorn concession stand.".\n'
                          '\n'
                          'Volume 5 - Actions\n'
                          '\n'
                          'Discovering is an action applying to nothing.\n'
                          'Understand "discover lobby" as discovering.\n'
                          'Carry out discovering:\n'
                          '\tsay "You discover the Lobby.".\n'
                          '\n'
                          'Talking is an action applying to one visible thing.\n'
                          'Understand "talk to [someone]" as talking.\n'
                          'Carry out talking the vendor:\n'
                          '\tsay "Fresh popcorn! Just one gold coin!".\n'
                          '\n'
                          'Volume 6 - Rules\n'
                          '\n'
                          'When play begins:\n'
                          '\tnow the gold coin is credited;\n'
                          '\tincrease the score by 1.\n'
                          '\n'
                          'After discovering:\n'
                          '\tif the Lobby is uncredited:\n'
                          '\t\tnow the Lobby is credited;\n'
                          '\t\tincrease the score by 1;\n'
                          '\tcontinue the action.\n'
                          '\n'
                          'After examining the workstation:\n'
                          '\tif the workstation is uncredited:\n'
                          '\t\tnow the workstation is credited;\n'
                          '\t\tincrease the score by 1;\n'
                          '\tcontinue the action.\n'
                          '\n'
                          'After talking the vendor:\n'
                          '\tif the vendor is uncredited:\n'
                          '\t\tnow the vendor is credited;\n'
                          '\t\tincrease the score by 1;\n'
                          '\tcontinue the action.\n'
                          '\n'
                          'Instead of giving the gold coin to the vendor:\n'
                          '\tif the vendor carries the popcorn:\n'
                          '\t\tnow the vendor carries the gold coin;\n'
                          '\t\tnow the player carries the popcorn;\n'
                          '\t\tsay "The vendor takes your coin and hands you a box of popcorn.";\n'
                          '\totherwise:\n'
                          '\t\tsay "The vendor has no more popcorn.".\n'
                          '\n'
                          'Every turn:\n'
                          '\tif the player carries the popcorn and the popcorn is uncredited:\n'
                          '\t\tnow the popcorn is credited;\n'
                          '\t\tincrease the score by 1;\n'
                          '\tif the score is the maximum score:\n'
                          '\t\tend the story finally saying "You win!".\n'
                          '\n'
                          'Volume 7 - Scenes\n'
                          '\n'
                          'Intermission is a scene.\n'
                          'Intermission begins when play begins.\n'
                          'Intermission ends when the score is the maximum score.\n'
                          '\n'
                          'Volume 8 - Tests\n'
                          '\n'
                          'Test lobby with "discover lobby / examine workstation / talk to vendor / give coin to vendor".\n')
            for filename, value in data.items():
                path = project/'Source/Story'/filename
                with path.open('x', encoding='utf-8') as out:
                    written.append(path)
                    if isinstance(value, list) and value:
                        out.write('[\n' + ',\n'.join('  '+json.dumps(row,ensure_ascii=False) for row in value) + '\n]\n')
                    else:
                        out.write(json.dumps(value,ensure_ascii=False,indent=2)+'\n')
            from runtime.CinterForgeSettings import ASSETS
            from runtime.CinterForgeRuntimeSDK import starter_members, release_root
            inputs = [(item, Path(relative)) for relative, item in starter_members(release_root()).items()]
            # Export the one canonical Terminal Card renderer and frames into
            # each portable project. Do not maintain a second source copy.
            inputs += [(ASSETS / 'cards' / name, Path('UI/WebsiteTheme/cards') / name)
                       for name in ('PersonCard.png','PlaceCard.png','ThingCard.png','StoryCard.png')]
            inputs.append((ASSETS / 'css/card-frames.css', Path('UI/WebsiteTheme/css/card-frames.css')))
            for item, relative in inputs:
                if any(part == '.DS_Store' or part.startswith('._') or part == '__MACOSX' for part in relative.parts):
                    continue
                if item.is_symlink():
                    raise ValueError('Unsafe starter asset: ' + str(item))
                if item.is_dir():
                    continue
                dest = project/relative if relative.parts[0] == 'Source' else project/'Source'/relative
                for parent in reversed(dest.parents):
                    if parent.is_relative_to(project) and not parent.exists():
                        parent.mkdir()
                        directories.append(parent)
                with dest.open('xb') as out:
                    written.append(dest)
                    payload = item.read_bytes()
                    if relative.as_posix() in ('Source/Media/Things/gold-coin/entity.json', 'Source/Media/Things/popcorn/entity.json'):
                        entity = json.loads(payload)
                        if entity['id'] == 'gold-coin':
                            entity.update(name='gold coin', description='A shiny gold coin.')
                        else:
                            entity.update(name='popcorn', description='A box of freshly popped popcorn.')
                        payload = (json.dumps(entity, ensure_ascii=False, indent=2)+'\n').encode('utf-8')
                    out.write(payload)
        except BaseException:
            for path in reversed(written):
                path.unlink(missing_ok=True)
            for directory in [*reversed(directories), project]:
                try: directory.rmdir()
                except OSError: pass
            raise
        return self._open_story(str(project))

    def _java_worlds(self, explicit=None):
        from runtime.CinterForgeJava import java_saves_destination, scan_java_worlds
        from runtime.CinterForgeCommands import _packaged_craftmaster
        if explicit is not None:
            if explicit.is_symlink() or not explicit.is_dir():
                raise ValueError('Choose an existing Java save folder')
            explicit = explicit.resolve(strict=True)
            if not (explicit / 'level.dat').is_file() or (explicit / 'db').is_dir():
                raise ValueError('Choose a Java save folder containing level.dat, not a Bedrock world')
            return [world for world in scan_java_worlds(_packaged_craftmaster(), [explicit.parent])
                    if Path(world['path']) == explicit]
        root = java_saves_destination(self.home, self.system)
        return scan_java_worlds(_packaged_craftmaster(), [root]) if root.is_dir() else []

    def _remember_world_binding(self, current, world):
        # Absolute machine-local paths are never added to portable Story data.
        binding = {key: world[key] for key in ('name', 'path', 'id')}
        self.world_bindings[str(current)] = binding
        self.persist()
        return {**self._story_state(), 'world_bound': True}

    def _bind_world(self, tail):
        current = self._current_story()
        if current is None:
            raise ValueError('Open a Story project first')
        if not tail:
            return {**self._story_state(), 'admin': self._run_story_world_command('choose-attach', current, None)}
        query = ' '.join(tail).strip()
        candidate = Path(query).expanduser()
        if candidate.is_absolute():
            matches = self._java_worlds(candidate)
        else:
            matches = [world for world in self._java_worlds() if query.casefold() in
                       {str(world[key]).casefold() for key in ('id', 'name', 'folder', 'command_name')}]
        if len(matches) != 1:
            raise ValueError('Choose one existing Java world by name or absolute save folder')
        world = matches[0]
        self._run_story_world_command('attach', current, world)
        # A successful CraftMaster attach, not a UI selection, creates the binding.
        return self._remember_world_binding(current, world)

    def _run_story_world_command(self, action, current, world):
        if self.story_world_command is None:
            raise RuntimeError('CraftMaster world operations unavailable')
        return self.story_world_command(action, current, world)

    def _bound_world_command(self, action):
        current = self._current_story()
        world = self.world_bindings.get(str(current)) if current else None
        if world is None:
            raise ValueError('Attach a Java world to the current Story first')
        if action != 'stop-java':
            self._seed_runtime_sdk(current)
        return self._run_story_world_command(action, current, world)

    def _application_command(self, args):
        # The Services scaffold is intentionally non-operational: no transfer or
        # credential writes can run until configuration and adapters are implemented.
        if not isinstance(args, list) or not args or len(args) > 64 or any(not isinstance(a, str) or len(a) > 4096 for a in args):
            raise ValueError('Invalid application command')
        family, *options = args
        if family == 'story':
            action = options[0] if options else 'help'
            tail = options[1:]
            if action == 'folders':
                if not tail or tail[0] not in ('projects','assets'):
                    return self._story_state()
                if len(tail) > 1:
                    return self._set_story_folder(tail[0], ' '.join(tail[1:]))
                return {'choose_folder': tail[0], **self._story_state()}
            if not self._folders_ready():
                raise ValueError('Set Projects Folder and Assets Folder in Story first')
            if action == 'recent':
                if not tail:
                    return self._story_state()
                if len(tail) != 1 or not tail[0].isdigit():
                    raise ValueError('Usage: story recent [1–5]')
                recent = self._recent_projects()
                index = int(tail[0])-1
                if not 0 <= index < len(recent):
                    raise ValueError('Recent Story is unavailable')
                return self._open_story(str(recent[index]))
            if action == 'open' and tail:
                return self._open_story(' '.join(tail))
            if action == 'open':
                return {'choose_story': True, **self._story_state()}
            if action == 'close' and not tail:
                if self._current_story() is None:
                    return self._story_state()
                self._select(str(self.default_workspace), 'folder')
                self.persist()
                return {'workspace_action': 'close', **self._story_state()}
            if action == 'build':
                current = self._current_story()
                if current is None:
                    raise ValueError('Open a Story project first')
                result = self._start_story_build({'story': current.name, 'source': ' '.join(tail) if tail else None})
                return result if result.get('choose_source') or result.get('not_implemented') else {'build': result}
            if action in ('publish','unpublish'):
                current = self._current_story()
                if current is None:
                    raise ValueError('Open a Story project first')
                if len(tail) != 1 or tail[0] not in ('internal', 'beta', 'release'):
                    raise ValueError(f'Usage: story {action} internal|beta|release')
                return {'build': self._start_story_publish(current, tail[0], unpublish=action=='unpublish')}
            if action == 'new':
                if not tail:
                    return {'new_story': True, **self._story_state()}
                return self._new_story(' '.join(tail))
            if action in ('attach', 'bind'):
                return self._bind_world(tail)
            if action == 'launch' and tail in (['java'], ['bedrock']):
                return self._bound_world_command('launch-' + tail[0])
            if action == 'stop' and tail == ['java']:
                return self._bound_world_command('stop-java')
            if action == 'convert' and not tail:
                return self._bound_world_command('convert')
            raise ValueError('Usage: story new|open|recent|close|attach|build|publish|launch java|launch bedrock|stop java|convert')
        if family == 'services' and options and options[0] in ('setup','publish','source','destinations','configure','server','status'):
            return {'not_implemented': True}
        if family == 'assets' and options and options[0] in ('import','setup','publish','report'):
            return {'not_implemented': True}
        if family in ('stories','worlds') and options and options[0] in ('report','setup','publish'):
            return {'not_implemented': True}
        if family == 'deploy':
            return {'not_implemented': True}
        raise ValueError('Unknown application command')

    def _story_projects(self):
        from runtime.CinterForgeState import _if_local_projects
        if self.project_folder:
            return sorted((p for p in self.project_folder.glob('STORY-*') if self._is_story(p)), key=lambda p:p.name.casefold())
        current = self._current_story()
        discovered = _if_local_projects(self.writable_root, [root for _, root in self.roots])
        return list(dict.fromkeys([*([current] if current else []), *self._recent_projects(), *discovered]))

    def _story_project(self, body):
        from runtime.CinterForgeState import _if_project_command
        projects = self._story_projects()
        if body.get('story'):
            query = str(body['story']).casefold()
            matches = [p for p in projects if query in (_if_project_command(p.name), p.name.casefold(),
                       p.name[6:].casefold(), p.name[6:].replace('-', ' ').casefold())]
            if len(matches) > 1:
                preferred = self.preferred_story_projects.get(_if_project_command(matches[0].name))
                if preferred in matches:
                    matches = [preferred]
        else:
            source = self._path(str(body.get('path') or '/'))
            if source is None or not source.is_file():
                raise FileNotFoundError('Select an existing Inform source file in the workspace')
            matches = [p for p in projects if source.is_relative_to(p)]
        if len(matches) != 1:
            raise ValueError('Select one STORY project in the authorized workspace or installed Projects folder; '
                             'open its source file if more than one copy exists')
        return matches[0]

    def _start_story_build(self, body):
        if self.build_job and self.build_job['state'] == 'running':
            raise RuntimeError('An Inform build is already running')
        project = self._story_project(body)
        self._seed_runtime_sdk(project)
        sources = self._inform_sources(project)
        if not sources:
            raise ValueError('Build requires an Inform 7 (.ni) file. You can still open and play this project.')
        selected = body.get('source')
        if selected is None and len(sources) > 1:
            return {'choose_source': True, 'sources': sources}
        selected = selected or sources[0]
        if selected not in sources:
            raise ValueError('Choose an Inform source inside this project')
        if len(sources) > 1:
            # The existing Server entry point accepts a story alias, not a
            # selected source. Never silently compile a different source.
            return {'not_implemented': True, 'reason': 'Server compiler source selection: ' + selected}
        from runtime.CinterForgeState import _if_project_command
        # The authorized project path and installed compiler/cache storage are
        # independent. A selected Projects folder is not a Builds root.
        storage = self.writable_root
        log_root = application_root() / 'Logs/CinterForgeTerminal/Stories'
        log_root.mkdir(parents=True, exist_ok=True)
        job = {'id': uuid.uuid4().hex, 'story': _if_project_command(project.name), 'state': 'running',
               'error': '', 'process': None, 'cancelled': False, 'project': project,
               'bound_world': self.world_bindings.get(str(project))}
        job['log'] = log_root / 'build.log'
        if any(path.is_symlink() for path in (job['log'], *job['log'].parents)):
            raise RuntimeError('Unsafe Story log path: ' + str(job['log']))
        job['log'].write_text('', encoding='utf-8')
        self.build_job = job

        def run():
            from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context, _runtime_if_resources
            try:
                with job['log'].open('w', encoding='utf-8') as output:
                    output.write('[Build] ' + project.name + '\n'); output.flush()
                    root = _server_environment_root(self.writable_root)
                    output.write('[Build] Project: ' + str(project) + '\n[Build] Source: ' + selected + '\n'); output.flush()
                    _runtime_if_resources(root, storage, "verify")
                    launcher, server, env = runtime_if_context(root, storage)
                    env['CINTERFORGE_IF_BUILD_PROJECT'] = str(project.resolve())
                    # Resolve the alias with Server's existing discovery contract, not a Terminal registry.
                    code = ('from pathlib import Path; import sys; '
                            'from cf.ifserver.data.world_data import story_alias; '
                            'from cf.ifserver.data.project_paths import configured_build_project; '
                            'from cf.ifserver.maintenance.story_build import run; '
                            'p=Path(sys.argv[1]).resolve();\n'
                            'if configured_build_project() != p: raise RuntimeError("RuntimeEnv did not accept the selected project")\n'
                            'run(Path(sys.argv[2]),story_alias(p.name,p.name[6:].replace("-"," ")))')
                    with self.lock:
                        if job['cancelled']:
                            raise RuntimeError('Build cancelled')
                        options = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
                        job['process'] = subprocess.Popen([str(launcher), '-B', '-u', '-c', code, str(project), str(server.parent)],
                            cwd=server, env=env, stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **options)
                    try:
                        result = job['process'].wait(timeout=3600)
                    except subprocess.TimeoutExpired:
                        self._stop_build_process(job)
                        raise RuntimeError('Inform build exceeded one hour')
                    if result:
                        raise RuntimeError(f'Server story build failed (exit {result}); see compiler output')
                    from runtime.assets.project_paths import project_semantic_root, project_game_root
                    if not project_semantic_root(project).is_dir() or not (project_game_root(project)/'index.html').is_file():
                        raise RuntimeError('Server story build did not produce semantic and Game outputs')
                    # Successful build: ask the exact bound Java owner to swap scripts.
                    # Do not stop, start, select, attach or rebuild native content here.
                    if job['bound_world'] and self.story_world_command is not None:
                        try:
                            live = self.story_world_command('reload-api',project,job['bound_world'])
                        except Exception as error:
                            raise RuntimeError('Story compiled; live API update failed (previous context retained if validation failed): '+str(error)) from error
                        output.write('[Build] '+live.get('message','API update not requested')+'\n');output.flush()
                    with self.lock:
                        self.preferred_story_projects[job['story']] = project
                        job['state'] = 'passed'
            except Exception as error:
                with job['log'].open('a', encoding='utf-8') as output:
                    output.write('[Build] FAILED: ' + str(error) + '\n')
                with self.lock:
                    job['state'], job['error'] = 'failed', str(error)
        threading.Thread(target=run, name='inform-build', daemon=True).start()
        return {'id': job['id'], 'story': job['story'], 'state': 'running'}

    def _start_story_publish(self, project, channel, *, unpublish=False):
        if self.build_job and self.build_job['state'] == 'running':
            raise RuntimeError('A Story operation is already running')
        if not unpublish and not (project/'Site/site-manifest.json').is_file():
            raise ValueError('Build the Story before publishing')
        log_root = application_root() / 'Logs/CinterForgeTerminal/Stories'
        log_root.mkdir(parents=True, exist_ok=True)
        job = {'id': uuid.uuid4().hex, 'story': project.name, 'state': 'running',
               'kind': 'unpublish' if unpublish else 'publish', 'error': '', 'process': None, 'cancelled': False, 'project': project}
        job['log'] = log_root / ('unpublish.log' if unpublish else 'publish.log')
        if any(path.is_symlink() for path in (job['log'], *job['log'].parents)):
            raise RuntimeError('Unsafe Story log path: ' + str(job['log']))
        job['log'].write_text('', encoding='utf-8')
        self.build_job = job

        def run():
            from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
            from runtime.assets.CinterForgeAssetCloudflare import _config_path
            try:
                with job['log'].open('w', encoding='utf-8') as output:
                    output.write('[Publish] ' + project.name + '\n'); output.flush()
                    launcher, server, env = runtime_if_context(_server_environment_root(self.writable_root), self.writable_root)
                    with self.lock:
                        if job['cancelled']:
                            raise RuntimeError('Publish cancelled')
                        options = {'creationflags': subprocess.CREATE_NEW_PROCESS_GROUP} if os.name == 'nt' else {'start_new_session': True}
                        job['process'] = subprocess.Popen([str(launcher), '-B', '-u', '-m',
                            'cf.build_cinterforge.interactiveFiction.publish_if_story_game', '--project', str(project), '--config', str(_config_path()), '--channel', channel, *(['--unpublish'] if unpublish else [])],
                            cwd=server, env=env, stdout=output, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **options)
                    try:
                        result = job['process'].wait(timeout=3600)
                    except subprocess.TimeoutExpired:
                        self._stop_build_process(job)
                        raise RuntimeError('Story Publish exceeded one hour')
                    if result:
                        raise RuntimeError(f'Story Publish failed (exit {result}); see publication output')
                    with self.lock:
                        job['state'] = 'passed'
            except Exception as error:
                with job['log'].open('a', encoding='utf-8') as output:
                    output.write('[Publish] FAILED: ' + str(error) + '\n')
                with self.lock:
                    job['state'], job['error'] = 'failed', str(error)
        threading.Thread(target=run, name='story-publish', daemon=True).start()
        return {'id': job['id'], 'story': job['story'], 'state': 'running', 'kind': job['kind']}

    def _stop_build_process(self, job):
        import signal
        job['cancelled'] = True
        process = job.get('process')
        if process and process.poll() is None:
            if os.name == 'nt':
                subprocess.run(['taskkill', '/PID', str(process.pid), '/T', '/F'],
                               stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False)
            else:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            process.wait(timeout=10)

    def _expire_rive_preview(self, token, worker, timer):
        with self.rive_lock:
            entry = self.rive_previews.get(token)
            if entry and entry[1] is worker and worker.timer is timer:
                self.rive_previews.pop(token)
                worker.close()

    def _touch_rive_preview(self, token, worker):
        if worker.timer:
            worker.timer.cancel()
        timer = threading.Timer(1800, lambda: self._expire_rive_preview(token, worker, timer))
        timer.daemon = True
        worker.timer = timer
        timer.start()

    def _rive_preview_operation(self, operation, body):
        # The same virtual-file authorization as the NI preview applies on
        # every turn. A token never grants access to a different workspace file.
        with self.lock:
            path = self._path(str(body.get('path') or '/'))
            if path is None or path.suffix.casefold() != '.rive' or (operation != 'rive-preview-close' and not path.is_file()):
                raise ValueError('Select an existing RiveScript .rive document')
            generation = self.rive_generation
        with self.rive_lock:
            if generation != self.rive_generation:
                raise ValueError('Workspace changed; reopen the preview')
            token = body.get('session')
            if operation == 'rive-preview-open':
                text = body.get('text')
                if not isinstance(text, str) or len(text.encode('utf-8')) > 1024 * 1024:
                    raise ValueError('RiveScript preview requires UTF-8 text (maximum 1 MiB)')
                if len(self.rive_previews) >= 8:
                    raise RuntimeError('Close an existing conversation preview first')
                from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
                launcher, server, env = runtime_if_context(_server_environment_root(self.writable_root), self.writable_root)
                worker = _RivePreview(launcher, server, env, self.writable_root, text)
                token = uuid.uuid4().hex
                self.rive_previews[token] = (path, worker)
                self._touch_rive_preview(token, worker)
                return {'session': token}
            if not isinstance(token, str):
                raise ValueError('Invalid conversation preview session')
            entry = self.rive_previews.get(token)
            if not entry or entry[0] != path:
                if operation == 'rive-preview-close':
                    return {'closed': True}
                raise ValueError('Conversation preview expired; reset the conversation')
            worker = entry[1]
            if operation == 'rive-preview-close':
                self.rive_previews.pop(token)
                worker.close()
                return {'closed': True}
            message = body.get('message')
            if not isinstance(message, str) or not message.strip() or len(message) > 4096:
                raise ValueError('Enter a message of 1–4096 characters')
            try:
                reply = worker.reply(message)
            except BaseException:
                self.rive_previews.pop(token, None)
                worker.close()
                raise
            self._touch_rive_preview(token, worker)
            return {'reply': reply}

    def site_talk_operation(self, preview_token, body):
        """Only a live, authorized generated Site capability can open Talk.

        The browser supplies a character and message, never a file path,
        context, player save, or execution request. The existing bounded
        private RuntimeEnv worker owns each conversation.
        """
        import time
        character = body.get('character')
        if not isinstance(character, str) or not character or len(character) > 256:
            raise ValueError('Select a story character')
        with self.lock:
            preview = self.html_previews.get(preview_token)
            if not preview or preview[2] <= time.monotonic():
                raise PermissionError('Site preview expired; reopen it')
            root = preview[0]
            if (root.name != 'Site' or not root.parent.name.startswith('STORY-')
                    or root.is_symlink() or root.parent.is_symlink()
                    or not any(root.is_relative_to(p) for _,p in self.roots)):
                raise PermissionError('Talk requires a generated Story Site preview')
            generation = self.rive_generation
        binding = ('site', preview_token, root, character)
        with self.rive_lock:
            if generation != self.rive_generation:
                raise PermissionError('Workspace changed; reopen Site')
            operation = body.get('operation')
            token = body.get('session')
            if operation == 'open':
                if len(self.rive_previews) >= 8:
                    raise RuntimeError('Close an existing conversation preview first')
                from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
                launcher, server, env = runtime_if_context(_server_environment_root(self.writable_root), self.writable_root)
                token = uuid.uuid4().hex
                worker = _RivePreview(launcher, server, env, self.writable_root,
                                      project=root.parent, character=character, session=token)
                self.rive_previews[token] = (binding, worker)
                self._touch_rive_preview(token, worker)
                return {'session': token, 'live': False}
            if not isinstance(token, str):
                raise ValueError('Invalid conversation session')
            entry = self.rive_previews.get(token)
            if not entry or entry[0] != binding:
                raise PermissionError('Conversation session expired or belongs to another character')
            worker = entry[1]
            if operation == 'close':
                self.rive_previews.pop(token)
                worker.close()
                return {'closed': True}
            if operation != 'reply':
                raise ValueError('Unknown Talk operation')
            message = body.get('message')
            if not isinstance(message, str) or not message.strip() or len(message) > 4096:
                raise ValueError('Enter a message of 1–4096 characters')
            try:
                reply = worker.reply(message)
            except BaseException:
                self.rive_previews.pop(token, None)
                worker.close()
                raise
            self._touch_rive_preview(token, worker)
            return {'reply': reply}

    def _close_rive_previews(self):
        with self.rive_lock:
            self.rive_generation += 1
            for _, worker in self.rive_previews.values():
                worker.close()
            self.rive_previews.clear()

    def close(self):
        with self.lock:
            self._close_rive_previews()
            if self.build_job and self.build_job['state'] == 'running':
                self._stop_build_process(self.build_job)

    def _story_build_output(self, body):
        job = self.build_job
        if not job or body.get('id') != job['id']:
            raise ValueError('Unknown story build')
        cursor = int(body.get('cursor', 0))
        if not 0 <= cursor <= job['log'].stat().st_size:
            raise ValueError('Invalid build output cursor')
        with job['log'].open('rb') as output:
            output.seek(cursor)
            data = output.read(65536)
            # Do not split a UTF-8 code point across successive polls.
            if data and job['state'] == 'running':
                cut = data.rfind(b'\n') + 1
                if cut:
                    data = data[:cut]
                elif len(data) < 65536:
                    data = b''
        next_cursor = cursor + len(data)
        return {'state': job['state'] if next_cursor >= job['log'].stat().st_size else 'running',
                'cursor': next_cursor, 'output': data.decode('utf-8', errors='replace'),
                'error': job['error'], 'story': job['story']}

    def operation(self, body: dict) -> dict:
        operation = body.get('operation')
        if operation in ('rive-preview-open', 'rive-preview-reply', 'rive-preview-close'):
            return self._rive_preview_operation(operation, body)
        if operation == 'inform7-preview':
            # The authorized workspace supplies an existing .ni document. The
            # editor may send its unsaved buffer; never write it or compile it.
            with self.lock:
                path = self._path(str(body.get('path') or '/'))
                if path is None or path.suffix.casefold() != '.ni' or not path.is_file():
                    raise ValueError('Select an existing Inform 7 .ni document')
                text = body.get('text')
                if not isinstance(text, str) or len(text.encode('utf-8')) > 1024 * 1024:
                    raise ValueError('Inform preview requires UTF-8 text (maximum 1 MiB)')
                project = self._current_story()
                if project is not None and not path.is_relative_to(project / 'Source'):
                    project = None
                overlays = body.get('overlays', {})
                allowed = {prefix+'/'+name+'.json' for prefix in ('Source/Story','Source','Data') for name in ('people','characters','places','rooms','things','objects','map','layout','walkthrough','world')}
                if (not isinstance(overlays, dict) or not set(overlays) <= allowed or
                        any(not isinstance(v,str) for v in overlays.values()) or
                        sum(len(v.encode('utf-8')) for v in overlays.values()) > 8*1024*1024):
                    raise ValueError('Invalid Inform overlay buffers')
                payload = dict(text=text, project=str(project) if project else None,
                               source_file=path.relative_to(project).as_posix() if project else None,
                               assets=str(self._asset_mount()) if self._asset_mount() else None,
                               buffers=overlays if project else {})
            from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
            launcher, server, env = runtime_if_context(_server_environment_root(self.writable_root), self.writable_root)
            code = ('import json,sys; from cf.ifserver.engine.source_topology import inform7_source_outline; '
                    'from cf.ifserver.engine.native_game import compile_native_profile; '
                    'from cf.ifserver.engine.story_bindings import inspect_story_bindings; '
                    'p=json.load(sys.stdin); t=p.pop("text"); o=inform7_source_outline(t); '
                    'n=compile_native_profile(t,outline=o); '
                    'print(json.dumps({"outline":o,"bindings":inspect_story_bindings(outline=o,profile=n,**p)},allow_nan=False))')
            try:
                result = subprocess.run([str(launcher), '-B', '-c', code], cwd=server, env=env,
                                        input=json.dumps(payload).encode('utf-8'), capture_output=True, timeout=30, check=False)
            except subprocess.TimeoutExpired as exc:
                raise RuntimeError('Server Inform source inspection timed out') from exc
            if result.returncode:
                raise RuntimeError('Server Inform preview unavailable: ' + result.stderr.decode('utf-8', errors='replace')[-1500:])
            return json.loads(result.stdout)
        with self.lock:
            if operation in ('story-workspace', 'story-website-preview', 'story-path-preview',
                             'story-experience-cards', 'story-attach-experience-card'):
                from runtime.CinterForgeStoryWorkspace import story_workspace_operation
                return story_workspace_operation(self, operation, body)
            if operation == 'html-preview-open':
                from runtime.CinterForgePreview import open_preview
                file = self._path(str(body.get('path') or '/'))
                if file is None:
                    raise ValueError('Select an HTML document')
                return open_preview(self, file, body.get('session'))
            if operation == 'html-preview-close':
                self.html_previews.pop(str(body.get('session','')),None)
                return {'closed':True}
            if operation == 'story-play-entry':
                project = self._current_story()
                from runtime.assets.project_paths import project_game_root
                if project is None or not (project_game_root(project)/'index.html').is_file():
                    raise ValueError('Build the current Story before playing')
                if body.get('id') is not None and (not self.build_job or self.build_job['id'] != body['id'] or self.build_job['state'] != 'passed' or self.build_job.get('project') != project):
                    raise ValueError('The completed build is not for the current Story')
                entry=(project_game_root(project)/'index.html').resolve()
                relative='/' + entry.relative_to(project).as_posix()
                if self._path(relative) != entry:
                    raise ValueError('Open the Story project root before playing')
                return {'path':relative}
            if operation == 'story-state':
                return self._story_state()
            if operation == 'prepare-code':
                return self._prepare_code()
            if operation == 'choose-story-folder':
                from runtime.CinterForgeStoryFolders import choose_folder
                group = body.get('group')
                if group not in ('projects','assets'):
                    raise ValueError('Invalid folder type')
                return choose_folder(self.system, 'Choose CinterForge ' + group.title() + ' Folder')
            if operation == 'application-command':
                expected = body.get('expected_project')
                if expected is not None and str(self._current_story()) != expected:
                    raise ValueError('The current Story changed; reopen Bind World.')
                return self._application_command(body.get('args'))
            if operation == 'layout-preview-reconciliation':
                # The same Server-owned source model feeds all Inform projects.
                # Only the selected project's authored layout is authorized here.
                project = self._story_project(body)
                layout = self._path(str(body.get('path') or '/'))
                if layout != (project / ('Source/Story/layout.json' if (project/'Source/Story').is_dir() else 'Source/layout.json' if (project/'Source/world.json').is_file() else 'Data/layout.json')).resolve() or not layout.is_relative_to(project):
                    raise ValueError('Select the authored project layout.json')
                from runtime.CinterForgeDevTools import _server_environment_root, runtime_if_context
                launcher, server, env = runtime_if_context(_server_environment_root(self.writable_root), self.writable_root)
                code = ('import json,sys; from pathlib import Path; '
                        'from cf.ifserver.data.project_source import inspect_inform7_map; '
                        'print(json.dumps(inspect_inform7_map(Path(sys.argv[1])), allow_nan=False))')
                result = subprocess.run([str(launcher), '-B', '-c', code, str(project)], cwd=server, env=env,
                                        capture_output=True, text=True, encoding='utf-8', timeout=30, check=False)
                if result.returncode:
                    raise RuntimeError('Server reconciliation unavailable: ' + result.stderr[-1500:])
                return {'reconciliation': json.loads(result.stdout)}
            if operation == 'layout-preview-geometry':
                from runtime.assets.CinterForgeAssetViews import root_for_state
                from runtime.assets.layout_preview import schematic_geometry
                return {'geometry': schematic_geometry(root_for_state(self.writable_root), body.get('paths'))}
            if operation == 'story-catalog':
                return {'stories': {key: {k: v for k, v in entry.items() if k != 'project_root'}
                                    for key, entry in self.story_catalog().items() if entry.get('project')}}
            if operation == 'build-story-start':
                return self._start_story_build(body)
            if operation == 'build-story-output':
                return self._story_build_output(body)
            if operation in ('host-stat', 'host-read-file', 'host-read-directory',
                             'reveal-host', 'reveal-workspace'):
                raw = body.get('path', '')
                target = (self._path(str(raw)) if operation == 'reveal-workspace'
                          else self._host_path(raw))
                if target is None:
                    target = self.selection if self.kind == 'workspace' else self.roots[0][1]
                if operation.startswith('reveal-'):
                    self._reveal_host_file(target)
                    return {'revealed': str(target)}
                if operation == 'host-stat':
                    info = target.stat()
                    return {'type': 'directory' if target.is_dir() else 'file',
                            'size': info.st_size, 'mtime': int(info.st_mtime * 1000)}
                if operation == 'host-read-directory':
                    if not target.is_dir():
                        raise NotADirectoryError('Not a host directory')
                    entries = []
                    for item in sorted(target.iterdir(), key=lambda entry: entry.name.casefold()):
                        if len(entries) >= 10000:
                            break
                        try:
                            checked = self._host_path(str(item))
                        except (ValueError, PermissionError, OSError):
                            continue
                        entries.append({'name': item.name,
                                        'type': 'directory' if checked.is_dir() else 'file'})
                    return {'entries': entries}
                if not target.is_file() or target.stat().st_size > self.MAX_FILE_BYTES:
                    raise ValueError('Host log/file is not readable or exceeds 8 MiB')
                return {'data': base64.b64encode(target.read_bytes()).decode('ascii')}
            if operation == 'workspace-state':
                return {'revision': str(self.revision), **self.details()}
            if operation in ('open-folder', 'open-workspace'):
                self._select(str(body.get('path', '')), 'folder' if operation == 'open-folder' else 'workspace')
                self.persist()
                return self.details()
            if operation == 'set-theme':
                theme = body.get('theme')
                if theme not in ('dark', 'light'):
                    raise ValueError('Theme must be dark or light')
                self.theme = theme
                self.persist()
                return {'theme': self.theme}
            raw = str(body.get('path', '/'))
            assets = self._asset_mount()
            documentation = self._documentation_mount()
            sdk = self._sdk_mount()
            if (assets or documentation) and raw == self.WORKSPACE_CONFIG:
                # Generated workspace definition, never a file in the Story.
                payload = json.dumps({'folders': self._workspace_folders()}).encode('utf-8')
                if operation == 'stat':
                    return {'type': 'file', 'size': len(payload), 'mtime': self.revision}
                if operation == 'read-file':
                    return {'data': base64.b64encode(payload).decode('ascii')}
                raise PermissionError('Generated workspace definition is read-only')
            target = self._path(raw)
            if operation == 'stat':
                if target is None:
                    return {'type': 'directory', 'size': 0, 'mtime': 0}
                info = target.stat()
                return {'type': 'directory' if target.is_dir() else 'file',
                        'size': info.st_size, 'mtime': int(info.st_mtime * 1000)}
            if operation == 'read-directory':
                if target is None:
                    reserved = {self.DOCUMENTATION_MOUNT[1:], self.WORKSPACE_CONFIG[1:]} if documentation else set()
                    return {'entries': [{'name': label, 'type': 'directory'} for label, _ in self.roots if label not in reserved]}
                if not target.exists():
                    raise FileNotFoundError('Workspace directory does not exist')
                if not target.is_dir():
                    raise NotADirectoryError('Not a workspace directory')
                entries = []
                for item in sorted(target.iterdir(), key=lambda p: p.name.casefold()):
                    if len(entries) >= 10000:
                        break
                    from runtime.CinterForgeStoryFolders import debris
                    if debris(item.name) or (raw == '/' and ((assets and item.name == self.ASSET_MOUNT[1:]) or
                            (documentation and item.name == self.DOCUMENTATION_MOUNT[1:]) or
                            (sdk and item.name == self.SDK_MOUNT[1:]) or
                            ((assets or documentation) and item.name == self.WORKSPACE_CONFIG[1:]))):
                        continue
                    # A symlink escaping this workspace cannot be followed.
                    try:
                        self._path(raw.rstrip('/') + '/' + item.name)
                    except (ValueError, PermissionError, OSError):
                        continue
                    entries.append({'name': item.name, 'type': 'directory' if item.is_dir() else 'file'})
                return {'entries': entries}
            if target is None or target == assets or target == sdk or (documentation and documentation.is_relative_to(target)) or any(target == root for _, root in self.roots):
                raise ValueError('Cannot modify the workspace root')
            if operation == 'schematic-preview':
                from runtime.assets.layout_preview import schematic_preview
                if target.suffix.casefold() != '.schem' or not target.is_file():
                    raise ValueError('Select a Sponge schematic')
                return schematic_preview(target)
            if operation == 'preview-read':
                if not target.is_file():
                    raise FileNotFoundError('Preview file does not exist')
                size = target.stat().st_size
                offset = int(body.get('offset', 0))
                if size > 64 * 1024 * 1024 or not 0 <= offset <= size:
                    raise ValueError('Preview exceeds 64 MiB or invalid offset')
                with target.open('rb') as stream:
                    stream.seek(offset)
                    data = stream.read(4 * 1024 * 1024)
                return {'data': base64.b64encode(data).decode('ascii'), 'size': size, 'next': offset + len(data)}
            if operation == 'read-file':
                if not target.exists():
                    raise FileNotFoundError('Workspace file does not exist')
                if not target.is_file() or target.stat().st_size > self.MAX_FILE_BYTES:
                    raise ValueError('File is not readable or is over 8 MiB')
                return {'data': base64.b64encode(target.read_bytes()).decode('ascii')}
            if documentation and target.is_relative_to(documentation) and operation in ('write-file', 'create-directory', 'delete', 'rename'):
                raise PermissionError('Packaged Documentation is read-only; edit the authored Markdown in the repository')
            if sdk and (target == sdk or target.is_relative_to(sdk)) and operation in ('write-file', 'create-directory', 'delete', 'rename'):
                raise PermissionError('Installed RuntimeSDK is read-only; edit the owner repository')
            if operation == 'write-file':
                raw_data = body.get('data', '')
                if not isinstance(raw_data, str) or len(raw_data) > self.MAX_FILE_BYTES * 2:
                    raise ValueError('File is too large')
                data = base64.b64decode(raw_data, validate=True)
                if len(data) > self.MAX_FILE_BYTES:
                    raise ValueError('File is over 8 MiB')
                if target.exists() and (target.is_dir() or body.get('overwrite') is False):
                    raise FileExistsError('File already exists')
                if not target.exists() and not body.get('create', False):
                    raise FileNotFoundError('File does not exist')
                target.write_bytes(data)
            elif operation == 'create-directory':
                target.mkdir()
            elif operation == 'delete':
                if target.is_dir():
                    if body.get('recursive'):
                        shutil.rmtree(target)
                    else:
                        target.rmdir()
                else:
                    target.unlink()
            elif operation == 'rename':
                destination_path = str(body.get('target', ''))
                if (assets or documentation) and destination_path == self.WORKSPACE_CONFIG:
                    raise PermissionError('Generated workspace definition is read-only')
                destination = self._path(destination_path)
                if destination is None or destination == assets or (documentation and documentation.is_relative_to(destination)) or any(destination == root for _, root in self.roots):
                    raise ValueError('Cannot replace the workspace root')
                if documentation and destination.is_relative_to(documentation):
                    raise PermissionError('Packaged Documentation is read-only')
                if sdk and (destination == sdk or destination.is_relative_to(sdk)):
                    raise PermissionError('Installed RuntimeSDK is read-only; edit the owner repository')
                if destination.exists() and not body.get('overwrite'):
                    raise FileExistsError('Destination already exists')
                if destination.exists() and destination.is_dir():
                    raise ValueError('Cannot overwrite a directory')
                target.replace(destination)
            else:
                raise ValueError('Unknown Code-OSS workspace operation')
            self.revision += 1
            return {'ok': True}


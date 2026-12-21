"""Native Desktop document composition and same-origin Card service routing.

The packaged WebApp is the only application shell. The original Terminal
markup is mounted as a persistent native-session surface in the same document.
No public/LAN page receives the native Card service credential or private UI.
"""
from __future__ import annotations

import hashlib
import html
from http.client import HTTPConnection, HTTPException
from concurrent.futures import Future, TimeoutError
from html.parser import HTMLParser
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import subprocess
import sys
import threading
import tempfile
from urllib.request import Request
from urllib.parse import parse_qs, unquote, urlencode, urlsplit

SITE = Path('WebApps/CinterForgeWebApp/2026/websites/dev')
SERVICE_PREFIX = '/card-service/'
DEV_ROOT = Path('Intermediates/CinterForgeTerminal/Dev')

def desktop_site(builds):
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        return Path(builds) / DEV_ROOT / 'WebApp/websites/dev'
    return Path(builds) / SITE



class _TerminalDocument(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=False)
        self.body = []
        self.scripts = []
        self.in_body = False

    def handle_starttag(self, tag, attrs):
        values = dict(attrs)
        if tag == 'body':
            self.in_body = True
        elif self.in_body:
            self.body.append(self.get_starttag_text())
        elif tag == 'script' and values.get('src'):
            source = values['src']
            if not re.fullmatch(r'/[A-Za-z0-9_./-]+\.js', source) or '..' in source.split('/'):
                raise ValueError(f'Unsafe Terminal script: {source}')
            self.scripts.append(source)

    def handle_startendtag(self, tag, attrs):
        if self.in_body:
            self.body.append(self.get_starttag_text())

    def handle_endtag(self, tag):
        if tag == 'body':
            self.in_body = False
        elif self.in_body:
            self.body.append(f'</{tag}>')

    def handle_data(self, data):
        if self.in_body:
            self.body.append(data)

    def handle_comment(self, data):
        if self.in_body:
            self.body.append(f'<!--{data}-->')

    def handle_entityref(self, name):
        if self.in_body:
            self.body.append(f'&{name};')

    def handle_charref(self, name):
        if self.in_body:
            self.body.append(f'&#{name};')


def compose_desktop(site: Path, terminal: Path, token: str, platform: str, *,
                    browser_debug: bool = False) -> bytes:
    """Compose the actual owner artifacts, with the original session script order."""
    document = (site / 'index.html').read_text(encoding='utf-8')
    parsed = _TerminalDocument()
    parsed.feed((terminal / 'index.html').read_text(encoding='utf-8'))
    parsed.close()
    if not parsed.scripts or 'id="terminal-output"' not in ''.join(parsed.body):
        raise RuntimeError('Terminal session document is incomplete')
    head = re.search(r'<head\b[^>]*>', document, re.I)
    opening = re.search(r'<html\b[^>]*>', document, re.I)
    closing = re.search(r'</body\s*>', document, re.I)
    if not head or not opening or not closing or 'data-workspace-container' not in document:
        raise RuntimeError('WebApp shell is incomplete')
    attributes = (' data-cinter-desktop="true" data-html-menus="show" data-cph-token="' +
                  html.escape(token, quote=True) + '" data-cinter-platform="' +
                  html.escape(platform, quote=True) + '"')
    if browser_debug:
        attributes += ' data-cinter-browser-debug="true"'
    document = document[:opening.end()-1] + attributes + document[opening.end()-1:]
    head = re.search(r'<head\b[^>]*>', document, re.I)
    # Native identity and the startup handshake must not depend on a separate
    # HTTP request. If that request is lost, the public WebApp otherwise starts
    # in browser mode and silently attempts its unrelated 20383 preview API.
    source = (terminal / 'client/CinterForgeDesktopBootstrap.js').read_text(encoding='utf-8')
    if re.search(r'</script', source, re.I):
        raise RuntimeError('Unsafe inline Desktop bootstrap')
    bootstrap = '<script data-cinter-source="/client/CinterForgeDesktopBootstrap.js">' + source + '</script>'
    document = document[:head.end()] + bootstrap + document[head.end():]
    # Load Terminal styles after the WebApp styles. They are scoped to its
    # session surface; the WebApp workspace and status bar remain authoritative.
    styles = '<link rel="stylesheet" href="/css/terminal.css"><link rel="stylesheet" href="/css/card-frames.css">'
    document = re.sub(r'</head\s*>', lambda match: styles + match.group(), document, count=1, flags=re.I)
    scripts = ['/client/CinterForgeDesktop.js', *parsed.scripts]
    mount = ('<section id="cinter-native-workspaces" hidden>' + ''.join(parsed.body) + '</section>' +
             ''.join('<script defer src="' + html.escape(source, quote=True) + '"></script>' for source in scripts))
    document = re.sub(r'</body\s*>', lambda match: mount + match.group(), document, count=1, flags=re.I)
    return document.encode('utf-8')


def native_request(handler) -> bool:
    """The existing HttpOnly native cookie plus exact loopback origin boundary."""
    if not handler._native_if_display():
        return False
    host = handler.headers.get('Host', '')
    if host != f'127.0.0.1:{handler.server.server_port}':
        return False
    if handler.headers.get('Sec-Fetch-Site') == 'cross-site':
        return False
    origin = handler.headers.get('Origin')
    return origin is None or origin == 'http://' + host


def serve_desktop(handler, path, terminal, resolve_static):
    if not native_request(handler):
        return False
    site = desktop_site(handler.server.builds)
    if path in ('/', '/index.html'):
        try:
            data = compose_desktop(site, terminal, handler.server.token, handler.server.system,
                                   browser_debug=getattr(handler.server, 'browser_debug', False))
        except (OSError, ValueError, RuntimeError) as error:
            handler.server.log_event(f'Desktop shell: {error}')
            handler._json(503, {'error': str(error)})
            return True
        handler._send(200, data, 'text/html; charset=utf-8', desktop_shell=True)
        return True
    # Only the packaged owner's public static assets, never arbitrary Builds
    # files. The existing Terminal resolver excludes private runtime files.
    # Hugo and the owner Converter use directory-index URLs. Resolve them
    # through the same safe static-file policy, only within the authenticated
    # integrated site (not a filesystem directory listing).
    static_path = path + 'index.html' if path.endswith('/') else path
    file = resolve_static(site, static_path)
    if file is None:
        return False
    content_type = ('application/manifest+json' if file.suffix.lower() == '.webmanifest'
                    else mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
    handler._send(200, file.read_bytes(), content_type,
                  same_origin_frame=file.suffix.lower() == '.html',
                  desktop_shell=file.suffix.lower() == '.html')
    return True



CONVERTER_API = '/creative-suite/media-encoder/api'


def developer_converter_engine_environment(builds, env):
    """Use the same verified Setup engine identities as native Converter Build.

    Finder does not inherit the developer shell PATH. Do not copy dynamically
    linked SDK binaries or probe arbitrary Homebrew locations at runtime.
    """
    receipt = Path(builds) / 'CreativeSuite/SDKs/cfconverter/mac/manifest.json'
    if not receipt.exists():
        # A self-contained local build may carry engines next to its CLI.
        return
    data = json.loads(receipt.read_text(encoding='utf-8'))
    if (data.get('schema') != 'cinterforge.cfconverter.engines.v1'
            or data.get('platform') != 'mac' or not isinstance(data.get('engines'), dict)):
        raise RuntimeError(f'Invalid Converter Setup engine receipt: {receipt}')
    for name in ('ffmpeg', 'ffprobe', 'magick', 'assimp'):
        record = data['engines'].get(name)
        if record is None:
            continue
        binary = Path(record.get('path', ''))
        if not binary.is_absolute() or not binary.is_file() or not os.access(binary, os.X_OK):
            raise RuntimeError(f'Converter Setup engine {name} unavailable: {binary}; run CC setup mac')
        with binary.open('rb') as stream:
            actual = hashlib.file_digest(stream, 'sha256').hexdigest()
        if actual != record.get('sha256'):
            raise RuntimeError(f'Converter Setup engine {name} hash mismatch: {binary}; run CC setup mac')
        env['CFCONVERTER_' + name.upper()] = str(binary)


class DevelopmentConverter:
    """The staged Converter owner, with an ephemeral authenticated loopback port.

    No public listener, source imports, or user-selected process/URL. This
    read-only integration does not enable conversion jobs or Pack mutations.
    """
    def __init__(self, owner):
        builds = owner.builds.resolve(strict=True)
        product = builds / 'CreativeSuite/Built/cfconverter/web/2026'
        script = product / 'ConverterLocalServer.py'
        frontend = product / 'frontend'
        executable = builds / 'CreativeSuite/Built/cfconverter/mac/2026/Output/Converter'
        for path in (script, frontend / 'index.html', executable):
            if not path.is_file() or not path.resolve().is_relative_to(builds):
                raise FileNotFoundError(f'Missing staged Converter input: {path}')
        if not os.access(executable, os.X_OK):
            raise PermissionError(f'Converter is not executable: {executable}')
        from runtime.CinterForgePaths import application_root
        env = dict(os.environ, PYTHONNOUSERSITE='1', PYTHONDONTWRITEBYTECODE='1')
        for name in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
            env.pop(name, None)
        env['PATH'] = str(application_root() / 'Toolchains/mac/env/bin') + os.pathsep + env.get('PATH', '')
        env['CFCONVERTER_JOB_ROOT'] = str(application_root() / 'Progress/Media/Jobs')
        developer_converter_engine_environment(builds, env)
        self.grant = secrets.token_urlsafe(36)
        self.ready = Future()
        self.startup_diagnostic = ""
        self.process = subprocess.Popen([sys.executable, '-u', str(script),
            '--frontend', str(frontend), '--builds', str(builds), '--cli', str(executable),
            '--port', '0', '--owner-stdin'], cwd=product, env=env,
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            text=True, encoding='utf-8', errors='replace', bufsize=1)
        self.reader = threading.Thread(target=self._read, args=(owner.log_event,), daemon=True)
        self.reader.start()
        try:
            self.process.stdin.write(self.grant + '\n')
            self.process.stdin.flush()
            self.port = self.ready.result(timeout=15)
            if self.process.poll() is not None:
                raise RuntimeError('Converter owner exited during startup')
        except BaseException:
            self.stop()
            raise

    def _read(self, log):
        for line in self.process.stdout:
            try:
                record = json.loads(line)
            except ValueError:
                record = None
            if not self.ready.done() and isinstance(record, dict) and 'converter_url' in record:
                port = record.get('port')
                if type(port) is int and 0 < port < 65536 and record['converter_url'] == f'http://127.0.0.1:{port}/':
                    self.ready.set_result(port)
                else:
                    self.ready.set_exception(RuntimeError('Invalid Converter owner readiness address'))
            else:
                # The HTTP owner already records request status; avoid logging query strings.
                if not re.search(r'"(?:GET|HEAD|POST) ', line):
                    diagnostic = line.rstrip().replace(self.grant, '[redacted]')[:1800]
                    if diagnostic and not self.ready.done():
                        self.startup_diagnostic = diagnostic
                    log('[Converter] ' + diagnostic)
        if not self.ready.done():
            detail = ': ' + self.startup_diagnostic if self.startup_diagnostic else ''
            self.ready.set_exception(RuntimeError('Converter owner exited before readiness' + detail))

    def stop(self):
        self.process.stdin.close()
        try:
            self.process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            self.process.kill()
            self.process.wait()
            raise RuntimeError('Converter owner did not stop after its ownership pipe closed')
        finally:
            self.reader.join(timeout=2)
            if not self.reader.is_alive():
                self.process.stdout.close()

    def request(self, method, route, payload=None, content_type=None):
        if self.process.poll() is not None:
            raise RuntimeError('Converter owner exited; restart debug dev')
        connection = HTTPConnection('127.0.0.1', self.port, timeout=30)
        try:
            headers = {'X-Cinter-Converter-Owner': self.grant}
            if content_type:
                headers['Content-Type'] = content_type
            connection.request(method, route, body=payload, headers=headers)
            response = connection.getresponse()
            mime = response.getheader('Content-Type', 'application/json')
            limit = 128 * 1024 * 1024 if mime.startswith('application/octet-stream') else 4 * 1024 * 1024
            body = response.read(limit + 1)
            if len(body) > limit:
                raise RuntimeError('Converter response exceeds limit')
            return response.status, mime, body, response.getheader('Content-Disposition')
        finally:
            connection.close()


def proxy_development_converter(handler, method):
    route = urlsplit(handler.path)
    if route.path != CONVERTER_API and not route.path.startswith(CONVERTER_API + '/'):
        return False
    owner = handler.server
    if not native_request(handler) or not (getattr(owner, 'browser_debug', False) or
            os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer'):
        handler._json(403, {'error': 'Converter requires an authenticated development host'})
        return True
    from runtime.CinterForgeCapabilities import test_entitlement_required
    if test_entitlement_required(handler, 'media'):
        return True
    sub = route.path[len(CONVERTER_API):]
    read_route = method == 'GET' and (sub in ('/health', '/formats', '/jobs', '/search') or
        re.fullmatch(r'/search/preview/[1-9][0-9]*|/download/[0-9a-f]{32}|/search/objaverse/[0-9a-f]{32}/(?:status|model)', sub))
    write_route = method == 'POST' and (sub in ('/upload', '/start') or
        re.fullmatch(r'/(settings|cancel|remove)/[0-9a-f]{32}|/search/objaverse/[0-9a-f]{32}/start', sub))
    if not (read_route or write_route) or (route.query and sub != '/search') or len(route.query) > 2048:
        handler._json(403, {'error': 'Unsupported Media service operation'})
        return True
    payload = None
    content_type = None
    if write_route:
        # Private owner cookie alone is not a cross-origin write capability.
        if handler.headers.get('Origin') != 'http://' + handler.headers.get('Host', ''):
            handler._json(403, {'error': 'Same-origin Media write required'})
            return True
        content_type = handler.headers.get('Content-Type', '')
        maximum = 128 * 1024 * 1024 if sub == '/upload' else 8192
        try:
            length = int(handler.headers.get('Content-Length', ''))
        except ValueError:
            length = -1
        if (not 0 < length <= maximum or handler.headers.get('Transfer-Encoding') or
                not content_type.startswith('multipart/form-data;' if sub == '/upload' else 'application/json')):
            handler._json(400, {'error': 'Invalid Media request length or content type'})
            return True
        payload = handler.rfile.read(length)
        if len(payload) != length:
            handler._json(400, {'error': 'Incomplete Media request'})
            return True
    try:
        with owner.converter_service_lock:
            if owner._stopping:
                raise RuntimeError('Terminal is stopping')
            if owner.converter_service is None:
                if owner.converter_service_error:
                    raise RuntimeError(owner.converter_service_error)
                try:
                    owner.converter_service = DevelopmentConverter(owner)
                    owner.log_event(f'Converter owner ready on private loopback port {owner.converter_service.port}')
                except (OSError, RuntimeError, ValueError, TimeoutError) as error:
                    owner.converter_service_error = str(error) or 'Converter owner readiness timed out'
                    raise RuntimeError(owner.converter_service_error) from error
            service = owner.converter_service
        target = route.path + ('?' + route.query if route.query else '')
        status, mime, body, disposition = service.request(method, target, payload, content_type)
        # No redirects, arbitrary HTML, or executable responses from the owner.
        if 300 <= status < 400:
            raise RuntimeError('Unexpected Converter owner redirect')
        if mime.startswith('application/json'):
            handler._send(status, body, mime)
        elif status == 200 and sub.startswith('/search/preview/') and mime == 'image/svg+xml':
            handler._send(status, body, mime)
        elif status == 200 and (sub.startswith('/download/') or re.fullmatch(r'/search/objaverse/[0-9a-f]{32}/model', sub)) and mime == 'application/octet-stream':
            handler._send(status, body, mime, attachment=disposition)
        else:
            raise RuntimeError('Unexpected Converter owner response: HTTP ' + str(status))
    except (OSError, RuntimeError, ValueError, HTTPException) as error:
        owner.log_event(f'Converter request {route.path}: {error}')
        handler._json(503, {'error': str(error)})
    return True

PUBLIC_REGISTRY_ARCHIVE = 'https://regzips.ucreg.io/reg/Cards.zip'
PUBLIC_REGISTRY_LIMIT = 128 * 1024 * 1024


def fetch_public_registry_archive():
    """Fixed public endpoint only; no private registry or user-supplied URL."""
    if sys.platform == 'darwin':
        # Use system trust on Mac, not a relocated Python CA path. No redirects
        # to other hosts, no curl user configuration, and no insecure option.
        with tempfile.TemporaryFile() as output:
            result = subprocess.run(['/usr/bin/curl', '-q', '--fail', '--silent',
                '--show-error', '--proto', '=https', '--max-time', '90',
                '--max-filesize', str(PUBLIC_REGISTRY_LIMIT),
                PUBLIC_REGISTRY_ARCHIVE], stdout=output, stderr=subprocess.PIPE,
                timeout=95, check=False)
            if result.returncode:
                raise RuntimeError('Public UCReg download failed: ' +
                                   result.stderr.decode('utf-8', 'replace').strip())
            output.seek(0)
            data = output.read(PUBLIC_REGISTRY_LIMIT + 1)
    else:
        # Refuse cross-origin redirects; the published archive has one owner.
        from urllib.request import HTTPRedirectHandler, build_opener
        class NoRedirect(HTTPRedirectHandler):
            def redirect_request(self, req, fp, code, msg, headers, newurl):
                raise RuntimeError('Unexpected public Registry redirect')
        with build_opener(NoRedirect()).open(Request(PUBLIC_REGISTRY_ARCHIVE), timeout=60) as response:
            data = response.read(PUBLIC_REGISTRY_LIMIT + 1)
    if len(data) > PUBLIC_REGISTRY_LIMIT or not data.startswith(b'PK\x03\x04'):
        raise RuntimeError('Public UCReg response is not a bounded ZIP archive')
    return data


def serve_public_registry_archive(handler):
    route = urlsplit(handler.path)
    if route.path != '/api/universe/public-registry':
        return False
    if route.query or not native_request(handler):
        handler._json(403, {'error': 'Authenticated native public Registry request required'})
        return True
    try:
        data = fetch_public_registry_archive()
        handler.server.log_event(f'Universe public UCReg archive: {len(data)} bytes')
        handler._send(200, data, 'application/zip')
    except (OSError, RuntimeError, subprocess.SubprocessError) as error:
        handler.server.log_event(f'Universe public UCReg acquisition failed: {error}')
        handler._json(503, {'error': str(error)})
    return True


def desktop_project_catalog(owner):
    """Expose native project identities, not filesystem paths or VM titles."""
    workspace = getattr(owner, 'code_workspace', None)
    if workspace is not None:
        with workspace.lock:
            projects = workspace._story_projects()
    else:
        from runtime.CinterForgeState import _if_local_projects
        projects = _if_local_projects(getattr(owner, 'mutable_builds', None))
    rows = {}
    for project in projects:
        rows.setdefault(project.name, {'story_id': project.name,
                        'title': project.name[6:].replace('-', ' '),
                        'alias': project.name.casefold()})
    return {'projects': sorted(rows.values(), key=lambda row: row['title'].casefold())}


def _playable_story_metadata(project, game):
    manifest = game / 'manifest.json'
    entry = game / 'index.html'
    if any(p.is_symlink() for p in (project, game, manifest, entry)) or not manifest.is_file() or not entry.is_file():
        return None
    meta = json.loads(manifest.read_text(encoding='utf-8'))
    if (meta.get('schema'), meta.get('kind'), meta.get('story_id'), meta.get('entry')) != (
            'cinterforge.if.packs.v4', 'playable-pack', project.name, 'index.html'):
        return None
    return meta


def desktop_story_pack_artwork(project, game):
    """Use the actual built Pack artwork (or its authored Project thumbnail)."""
    for folder in (game, project):
        for name in ('thumbnail.png', 'thumbnail.jpg', 'thumbnail.jpeg', 'thumbnail.webp'):
            path = folder / name
            if (not any(p.is_symlink() for p in (project, folder, path)) and path.is_file()
                    and path.resolve().is_relative_to(project.resolve()) and path.stat().st_size <= 16 * 1024 * 1024):
                return path
    return None


def desktop_story_pack_catalog(owner):
    """Only expose built, playable installed Story packs; not authoring-only projects."""
    from runtime.assets.project_paths import project_game_root
    workspace = owner.code_workspace
    with workspace.lock:
        rows = {}
        for project in workspace._story_projects():
            game = project_game_root(project)
            meta = _playable_story_metadata(project, game)
            if meta is None:
                continue
            rows.setdefault(project.name, {'story_id': project.name,
                'title': meta.get('title') or project.name[6:].replace('-', ' '),
                'description': meta.get('description') or '', 'author': meta.get('author') or '',
                'version': meta.get('version') or '', 'site': (project / 'Site/index.html').is_file(),
                'artwork': '/api/collection/story-packs/artwork/' + project.name if desktop_story_pack_artwork(project, game) else ''})
        return {'packs': sorted(rows.values(), key=lambda row: row['title'].casefold())}


def desktop_story_pack_preview(owner, story_id, mode):
    from runtime.assets.project_paths import project_game_root
    from runtime.CinterForgePreview import open_preview
    if mode not in ('game', 'site'):
        raise ValueError('Invalid Story Pack action')
    workspace = owner.code_workspace
    with workspace.lock:
        project = workspace._story_project({'story': story_id}) if story_id else workspace._current_story()
        if project is None or project not in workspace._story_projects():
            raise FileNotFoundError('Select a built Story in Code first')
        game = project_game_root(project)
        if _playable_story_metadata(project, game) is None:
            raise FileNotFoundError('Build the Story before playing')
        entry = (game if mode == 'game' else project / 'Site') / 'index.html'
        if any(p.is_symlink() for p in (entry, entry.parent, project)) or not entry.resolve().is_relative_to(project.resolve()):
            raise ValueError('Unsafe Story Pack entry')
        return open_preview(workspace, entry.resolve())


def card_service_launch_contract(owner):
    """Resolve the one staged CardService for the explicit native runtime mode.

    Xcode/developer hosts run from sibling Builds, while the Mac producer
    stages the service in its local development intermediates. Installed
    applications use their own embedded Builds. Never search for a second
    environment or use an old service as a recovery path.
    """
    root = owner.builds
    if owner.system == 'mac' and os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        configured = os.environ.get('CINTER_BUILDS_ROOT')
        if not configured or Path(configured).resolve() != root.resolve():
            raise RuntimeError('Developer Card service requires the explicit sibling Builds root')
        root = root / DEV_ROOT
    manifest = root / 'CardService/launch.json'
    launch = json.loads(manifest.read_text(encoding='utf-8'))
    if launch.get('schema') != 'cinterforge.desktop-card-service.v1':
        raise RuntimeError(f'Invalid staged Card service launch contract: {manifest}')
    prefix = root.relative_to(owner.builds)
    inputs = []
    for name in ('interpreter', 'entrypoint'):
        relative = Path(launch[name])
        if relative.is_absolute() or '..' in relative.parts or not relative.parts:
            raise ValueError(f'Invalid staged Card service {name}: {relative}')
        inputs.append((prefix / relative).as_posix())
    return inputs


VIRTUAL_FOLDERS = '/api/v1/virtual-folders'


def collection_file_target(handler, target):
    """Normalize actual Collection metadata references, not arbitrary host paths."""
    parameters = parse_qs(urlsplit(target).query, keep_blank_values=True)
    if set(parameters) not in ({'ref'}, {'path'}):
        raise ValueError('Expected one Collection file reference')
    key = next(iter(parameters))
    if len(parameters[key]) != 1:
        raise ValueError('Expected one Collection file reference')
    ref = parameters[key][0]
    if '\\' in ref or '\x00' in ref:
        raise ValueError('Invalid Collection file reference')
    if key == 'path':
        from runtime.CinterForgePaths import application_root
        path = Path(ref)
        if not path.is_absolute() or '..' in path.parts:
            raise ValueError('Invalid Collection file path')
        # Native gallery responses can contain absolute paths. Convert only
        # paths inside the declared native data root to canonical references.
        root = application_root()
        try:
            ref = path.relative_to(root).as_posix()
        except ValueError:
            raise ValueError('Collection file path is outside native data') from None
    else:
        if ref.startswith('repo:'):
            ref = ref[5:]
        if ref.startswith('Builds/'):
            ref = ref[7:]
    parts = ref.split('/')
    if (':' in ref or any(not part or part in ('.', '..') or part.startswith('.') for part in parts)
            or len(parts) < 2):
        raise ValueError('Invalid Collection file reference')
    # Catalog faces and metadata are not installed Pack payloads. Both are
    # readable through the same private file gateway.
    allowed = (ref.startswith(('PlugIns/', 'DLC/Packs/', 'Registry/'))
               or ref == 'Catalog/cinterforge_catalog_metadata.json'
               or (ref.startswith(('Catalog/Packs/', 'Catalog/Templates/', 'Cards/'))
                   and Path(ref).suffix.lower() in ('.jpg', '.jpeg', '.png', '.webp')))
    if not allowed:
        raise ValueError('Only installed Card/Pack/Registry references are available')
    return '/cinter/file?' + urlencode({'ref': ref})


def proxy_card_service(handler, method):
    """Native-only access to the established local Server API, not a LAN proxy."""
    path = urlsplit(handler.path).path
    conversation_routes = {'/cinter.conversation.list', '/cinter.conversation.load',
                           '/cinter.conversation.create', '/cinter.conversation.save',
                           '/cinter.feedback.vote', '/cinter.feedback.correct',
                           '/cinter.models.list', '/rag.status', '/rag.pack.list', '/cinter.chat'}
    aliases = {'/automation/installed-plugins', '/cinter/file', '/cinter/plugin-script', '/user'} | conversation_routes
    virtual_folder = path == VIRTUAL_FOLDERS or path.startswith(VIRTUAL_FOLDERS + '/')
    if not path.startswith(SERVICE_PREFIX) and path not in aliases and not virtual_folder:
        return False
    if not native_request(handler):
        if path in aliases and path not in conversation_routes:
            return False
        handler._json(403, {'error': 'Native Desktop authorization required'})
        return True
    # Reject cross-origin forms even where a browser omits Sec-Fetch-Site.
    if method not in ('GET', 'HEAD') and handler.headers.get('Origin') != 'http://' + handler.headers.get('Host', ''):
        handler._json(403, {'error': 'Same-origin Desktop request required'})
        return True
    target = handler.path if path in aliases or virtual_folder else handler.path[len(SERVICE_PREFIX)-1:]
    decoded = unquote(target)
    if ('\\' in decoded or '\x00' in decoded or
            any(part == '..' for part in decoded.split('?')[0].split('/'))):
        handler._json(400, {'error': 'Invalid Card service path'})
        return True
    # The existing API accepts file paths and arbitrary commands. Expose only
    # the reviewed Collection/Forge/Universe route families; paid operations
    # are not granted by the browser tab registry.
    route = urlsplit(target).path
    # Registry/image access is shared with free Universe and startup preflight.
    if route == '/identifire/native-operation':
        from runtime.CinterForgeCapabilities import test_entitlement_required
        if test_entitlement_required(handler, 'identifire'):
            return True
    reads = {'/Code/Workspaces/app_mode.json', '/gallery', '/user', '/nextControlCardUCI',
             '/api/v1/virtual-folders', '/native/feature-inventory', '/native/forge-models', '/native/forge-generation', '/native/forge-image',
             '/automation/installed-plugins', '/cinter/file', '/cinter/plugin-script', '/identifire/image', '/identifire/registry', '/chat', '/title'}
    writes = {'/saveCard', '/lastLoadedCard', '/api/v1/virtual-folders',
              '/identifire/native-cache', '/identifire/native-operation', '/registryCache', '/native/forge-models', '/native/forge-generation'} | conversation_routes
    folder_item = route.startswith(VIRTUAL_FOLDERS + '/')
    folder_route = route == VIRTUAL_FOLDERS or folder_item
    folder_allowed = (method == 'GET' or
                      (method == 'POST' and (route == VIRTUAL_FOLDERS or
                       route.endswith(('/cards', '/metadata')))) or
                      (method == 'DELETE' and folder_item))
    if not ((folder_route and folder_allowed) or
            (not folder_route and method == 'GET' and route in reads) or
            (method == 'HEAD' and route in ('/cinter/file', '/user', '/identifire/image', '/identifire/registry')) or
            (not folder_route and method == 'POST' and route in writes)):
        handler._json(403, {'error': f'Card route not available in Desktop: {route}'})
        return True
    if route in conversation_routes and urlsplit(target).query:
        handler._json(400, {'error': 'Conversation routes accept request bodies, not query commands'})
        return True
    if route == '/automation/installed-plugins' and urlsplit(target).query:
        handler._json(403, {'error': 'Only read-only installed plugin inventory is available'})
        return True
    if route == '/cinter/file':
        try:
            target = collection_file_target(handler, target)
        except ValueError as error:
            handler._json(403, {'error': str(error)})
            return True
    if route == '/user':
        query = unquote(urlsplit(target).query).split('?')[0].split('&')[0]
        if (not query.startswith(('/Cards/', '/Templates/', '/Registry/')) or
                any(part in ('.', '..') for part in query.split('/')) or '\\' in query or ':' in query):
            handler._json(403, {'error': 'Invalid Collection asset path'})
            return True
        if query.startswith(('/Cards/', '/Templates/')):
            ref = query.lstrip('/')
            if ref.startswith('Templates/'):
                ref = 'PlugIns/' + ref
            try:
                target = collection_file_target(handler, '/cinter/file?' + urlencode({'ref': ref}))
            except ValueError as error:
                handler._json(403, {'error': str(error)})
                return True
    if method == 'HEAD' and urlsplit(target).path not in ('/cinter/file', '/identifire/image', '/identifire/registry'):
        handler._json(405, {'error': 'HEAD is only supported for Card files'})
        return True
    owner = handler.server
    if route == '/Code/Workspaces/app_mode.json' and owner.card_service is None:
        from runtime.CinterForgeCardService import CinterForgeCardService
        with owner.card_service_lock:
            if owner.card_service is None:
                try:
                    if owner._stopping:
                        raise RuntimeError('Terminal is stopping')
                    interpreter, entrypoint = card_service_launch_contract(owner)
                    owner.card_service = CinterForgeCardService.launch(
                        owner.builds, interpreter, entrypoint, owner.mutable_builds,
                        log=owner.log_event)
                except (OSError, RuntimeError, ValueError, KeyError) as error:
                    owner.log_event(f'Desktop Card service startup: {error}')
                    handler._json(503, {'error': str(error)})
                    return True
    service = owner.card_service
    if service is None:
        handler._json(503, {'error': 'CinterCore has not started'})
        return True
    try:
        length = int(handler.headers.get('Content-Length', '0'))
        if length < 0 or length > 64 * 1024 * 1024:
            raise ValueError('Card request exceeds size limit')
        body = handler.rfile.read(length) if method not in ('GET', 'HEAD') else None
        if route == '/cinter.chat':
            # Stream the actual Server-owned events. Once headers have been sent,
            # a transport failure closes the response rather than emitting a second HTTP status.
            with service.open_response(method, target, body=body,
                    content_type=handler.headers.get('Content-Type'),
                    accept=handler.headers.get('Accept'), timeout=120) as response:
                handler.send_response(response.status)
                handler.send_header('Content-Type', response.getheader('Content-Type') or 'text/plain')
                handler.send_header('Cache-Control', 'no-store')
                handler.send_header('X-Content-Type-Options', 'nosniff')
                handler.send_header('Connection', 'close')
                handler.close_connection = True
                handler.end_headers()
                try:
                    while chunk := response.read1(65536):
                        handler.wfile.write(chunk)
                        handler.wfile.flush()
                except (OSError, HTTPException) as error:
                    handler.server.log_event(f'Desktop chat stream interrupted: {error}')
            return True
        if urlsplit(target).path in ('/cinter/file', '/identifire/image', '/identifire/registry') and method in ('GET', 'HEAD'):
            # The Server owns file resolution and HTTP range semantics. Preserve
            # its status, length and validators; never download the whole Card
            # into the proxy to manufacture a partial response.
            with service.open_response(method, target,
                    accept=handler.headers.get('Accept'),
                    range_header=handler.headers.get('Range'),
                    if_range=handler.headers.get('If-Range')) as response:
                handler.send_response(response.status)
                for name in ('Content-Type', 'Content-Length', 'Content-Range',
                             'Accept-Ranges', 'ETag', 'Last-Modified', 'Content-Encoding', 'Vary'):
                    value = response.getheader(name)
                    if value is not None:
                        handler.send_header(name, value)
                handler.send_header('Cache-Control', 'no-store')
                handler.send_header('X-Content-Type-Options', 'nosniff')
                handler.send_header('X-Frame-Options', 'DENY')
                handler.send_header('Referrer-Policy', 'no-referrer')
                handler.send_header('Content-Security-Policy', "default-src 'self'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; style-src 'self' 'unsafe-inline'; connect-src 'self' ws://*:20303; frame-src 'self' https://infinitemac.org http://127.0.0.1:20330; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
                if response.getheader('Content-Length') is None:
                    handler.send_header('Connection', 'close')
                    handler.close_connection = True
                handler.end_headers()
                if method == 'GET':
                    try:
                        while chunk := response.read(65536):
                            handler.wfile.write(chunk)
                    except (OSError, HTTPException) as error:
                        handler.close_connection = True
                        owner.log_event(f'Card file stream interrupted: {error}')
            return True
        if route in ('/identifire/native-operation', '/saveCard'):
            with service.open_response(method, target, body=body, content_type=handler.headers.get('Content-Type'), timeout=180) as response:
                handler._send(response.status, response.read(), response.getheader('Content-Type') or 'application/json')
            return True
        status, content_type, data = service.request(method, target, body=body,
            content_type=handler.headers.get('Content-Type'), accept=handler.headers.get('Accept'))
        if route == '/Code/Workspaces/app_mode.json' and status == 200:
            state = getattr(owner, 'development_entitlements', None)
            if state is not None and state.enabled:
                payload = json.loads(data)
                payload.update(state.snapshot())
                data = json.dumps(payload).encode('utf-8')
        handler._send(status, data, content_type or 'application/octet-stream')
    except (OSError, HTTPException, RuntimeError, ValueError) as error:
        handler.server.log_event(f'Card service request failed: {method} {route}: {error}')
        handler._json(502, {'error': str(error)})
    return True

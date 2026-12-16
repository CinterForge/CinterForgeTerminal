"""Native Desktop document composition and same-origin Card service routing.

The packaged WebApp is the only application shell. The original Terminal
markup is mounted as a persistent native-session surface in the same document.
No public/LAN page receives the native Card service credential or private UI.
"""
from __future__ import annotations

import html
from html.parser import HTMLParser
import json
import mimetypes
import os
from pathlib import Path
import re
from urllib.parse import parse_qs, unquote, urlsplit

SITE = Path('WebApps/CinterForgeWebApp/2026/websites/dev')
SERVICE_PREFIX = '/card-service/'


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


def compose_desktop(site: Path, terminal: Path, token: str, platform: str) -> bytes:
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
    document = document[:opening.end()-1] + attributes + document[opening.end()-1:]
    head = re.search(r'<head\b[^>]*>', document, re.I)
    bootstrap = '<script src="/client/CinterForgeDesktopBootstrap.js"></script>'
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
    site = handler.server.builds / SITE
    if path in ('/', '/index.html'):
        try:
            data = compose_desktop(site, terminal, handler.server.token, handler.server.system)
        except (OSError, ValueError, RuntimeError) as error:
            handler.server.log_event(f'Desktop shell: {error}')
            handler._json(503, {'error': str(error)})
            return True
        handler._send(200, data, 'text/html; charset=utf-8', desktop_shell=True)
        return True
    # Only the packaged owner's public static assets, never arbitrary Builds
    # files. The existing Terminal resolver excludes private runtime files.
    file = resolve_static(site, path)
    if file is None:
        return False
    content_type = ('application/manifest+json' if file.suffix.lower() == '.webmanifest'
                    else mimetypes.guess_type(file.name)[0] or 'application/octet-stream')
    handler._send(200, file.read_bytes(), content_type,
                  same_origin_frame=file.suffix.lower() == '.html',
                  desktop_shell=file.suffix.lower() == '.html')
    return True


def card_service_launch_contract(owner):
    """Resolve the one staged CardService for the explicit native runtime mode.

    Xcode/developer hosts run from sibling Builds, while the Mac producer
    stages the service inside its canonical release application. Installed
    applications use their own embedded Builds. Never search for a second
    environment or use an old service as a recovery path.
    """
    root = owner.builds
    if owner.system == 'mac' and os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
        configured = os.environ.get('CINTER_BUILDS_ROOT')
        if not configured or Path(configured).resolve() != root.resolve():
            raise RuntimeError('Developer Card service requires the explicit sibling Builds root')
        root = (root / 'Applications/CinterForgeTerminal/Applications/mac/arm64/Release'
                / 'CinterForge Terminal.app/Contents/Resources/Builds')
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


def proxy_card_service(handler, method):
    """Native-only access to the established local Server API, not a LAN proxy."""
    path = urlsplit(handler.path).path
    aliases = {'/automation/installed-plugins', '/cinter/file', '/cinter/plugin-script'}
    if not path.startswith(SERVICE_PREFIX) and path not in aliases:
        return False
    if not native_request(handler):
        if path in aliases:
            return False
        handler._json(403, {'error': 'Native Desktop authorization required'})
        return True
    # Reject cross-origin forms even where a browser omits Sec-Fetch-Site.
    if method != 'GET' and handler.headers.get('Origin') != 'http://' + handler.headers.get('Host', ''):
        handler._json(403, {'error': 'Same-origin Desktop request required'})
        return True
    target = handler.path if path in aliases else handler.path[len(SERVICE_PREFIX)-1:]
    decoded = unquote(target)
    if ('\\' in decoded or '\x00' in decoded or
            any(part == '..' for part in decoded.split('?')[0].split('/'))):
        handler._json(400, {'error': 'Invalid Card service path'})
        return True
    # The existing API accepts file paths and arbitrary commands. Expose only
    # the reviewed Collection/Forge/Universe route families; paid operations
    # are not granted by the browser tab registry.
    route = urlsplit(target).path
    reads = {'/Code/Workspaces/app_mode.json', '/gallery', '/user', '/nextControlCardUCI',
             '/api/v1/virtual-folders', *aliases}
    writes = {'/saveCard', '/lastLoadedCard', '/api/v1/virtual-folders'}
    if route not in (reads if method == 'GET' else writes) and not route.startswith('/api/v1/virtual-folders/'):
        handler._json(403, {'error': f'Card route not available in Desktop: {route}'})
        return True
    if route == '/automation/installed-plugins' and urlsplit(target).query:
        handler._json(403, {'error': 'Only read-only installed plugin inventory is available'})
        return True
    if route == '/cinter/file':
        parameters = parse_qs(urlsplit(target).query)
        refs = parameters.get('ref', [])
        ref = refs[0] if len(refs) == 1 else ''
        if ref.startswith('repo:'):
            ref = ref[5:]
        if ref.startswith('Builds/'):
            ref = ref[7:]
        if (set(parameters) != {'ref'} or not ref.startswith(('PlugIns/', 'DLC/Packs/', 'Registry/'))
                or any(part in ('', '.', '..') for part in ref.split('/'))
                or '\\' in ref or ':' in ref or '\x00' in ref):
            handler._json(403, {'error': 'Only installed Card/Pack/Registry references are available'})
            return True
    if route == '/user':
        query = unquote(urlsplit(target).query).split('?')[0].split('&')[0]
        if (not query.startswith(('/Cards/', '/Templates/', '/Registry/')) or
                any(part in ('.', '..') for part in query.split('/')) or '\\' in query or ':' in query):
            handler._json(403, {'error': 'Invalid Collection asset path'})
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
        body = handler.rfile.read(length) if method != 'GET' else None
        status, content_type, data = service.request(method, target, body=body,
            content_type=handler.headers.get('Content-Type'), accept=handler.headers.get('Accept'))
        handler._send(status, data, content_type or 'application/octet-stream')
    except (OSError, RuntimeError, ValueError) as error:
        handler.server.log_event(f'Card service request failed: {error}')
        handler._json(502, {'error': str(error)})
    return True

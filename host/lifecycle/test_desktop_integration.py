"""Offline integration contract tests; no native UI or production site fixtures.

The actual Terminal session document and WebApp owner registry are inputs. The
small test site and transport doubles deliberately do not claim native acceptance.
"""
import hashlib
import importlib.util
import io
import json
import os
from pathlib import Path
import subprocess
from types import SimpleNamespace
import zipfile

import pytest

REPO = Path(__file__).resolve().parents[2]
WEBAPP = REPO.parent / 'CinterForgeWebApp'


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


DESKTOP = load_module('desktop', REPO / 'webapp/runtime/CinterForgeDesktop.py')
STAGE = load_module('card_stage', REPO / 'host/lifecycle/card_service_dependency.py')


def test_registry():
    registry = json.loads((WEBAPP / 'static/Code/Workspaces/Workspaces.json').read_text())['workspaces']
    desktop = [item for item in registry if 'Desktop' in item.get('featureFlag', [])]
    assert [item['name'] for item in desktop if not item.get('entitlement')] == [
        'Terminal', 'Collection', 'Cinter', 'Forge', 'Universe', 'Publish']
    assert [item['name'] for item in desktop] == [
        'Terminal', 'Collection', 'Cinter', 'Forge', 'Universe', 'Code', 'Publish', 'Media', 'Voxel', 'Identifire', 'Vault']
    assert {item['name'] for item in desktop if item.get('entitlement')} == {
        'Code', 'Media', 'Voxel', 'Identifire', 'Vault'}
    assert desktop[0]['nativeWorkspace'] is True
    media = next(item for item in desktop if item['name'] == 'Media')
    assert media['entitlement'] == 'converter' and media['defaultTool'] == 'convert'
    assert [tool['label'] for tool in media['tools']] == ['Suite', 'Search', 'Convert']
    vault = next(item for item in desktop if item['name'] == 'Vault')
    assert 'viewOf' not in vault and vault['html'] == 'Vault.html'
    assert (WEBAPP / 'static/Code/Workspaces/Vault/Vault.js').is_file()
    assert (WEBAPP / 'static/Code/Workspaces/Vault/Vault.json').is_file()
    assert 'vaultonly = true' in (WEBAPP / 'content/Workspaces/Vault/Vault.md').read_text()
    assert 'collection/shell.html' in (WEBAPP / 'layouts/workspace/vault.html').read_text()


@pytest.mark.parametrize('platform', ['mac', 'win', 'linux'])
@pytest.mark.parametrize('browser_debug', [False, True])
def test_one_desktop_document(tmp_path, platform, browser_debug):
    # The actual Hugo template determines the shell's mounts. The fixture is
    # only its document boundary; no application code or runtime is replaced.
    template = (WEBAPP / 'layouts/_default/index.html').read_text()
    for marker in ('data-workspace-switcher', 'data-workspace-container', 'id="mainBody"'):
        assert marker in template
    (tmp_path / 'index.html').write_text('<html><head><script src="/Code/CinterForge.js"></script></head>'
        '<body id="mainBody"><div data-workspace-switcher></div><div id="workspace" '
        'data-workspace-container></div></body></html>')
    document = DESKTOP.compose_desktop(tmp_path, REPO / 'webapp', 'test&token', platform,
                                       browser_debug=browser_debug).decode()
    assert document.count('<html') == 1 and document.count('<body') == 1
    assert document.count('data-workspace-switcher') == 1
    assert document.count('id="terminal-output"') == 1
    assert document.index('CinterForgeDesktopBootstrap.js') < document.index('/Code/CinterForge.js')
    assert '<script data-cinter-source="/client/CinterForgeDesktopBootstrap.js">' in document
    assert '<script src="/client/CinterForgeDesktopBootstrap.js">' not in document
    assert document.index('window.CINTERFORGE_DESKTOP_HOST = true;') < document.index('/Code/CinterForge.js')
    assert document.index('CinterForgeDesktop.js') < document.index('CinterForgeSessions.js')
    assert document.index('id="workspace"') < document.index('id="cinter-native-workspaces"')
    assert 'data-cph-token="test&amp;token"' in document
    assert f'data-cinter-platform="{platform}"' in document
    assert ('data-cinter-browser-debug="true"' in document) is browser_debug
    assert document.count('id="code-menu-zone"') == 1


def test_desktop_failed_resource_does_not_enter_public_workspace(tmp_path):
    import shutil
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable:
        pytest.skip('Chromium not installed')
    (tmp_path / 'index.html').write_text('<html><head><script src="/Code/CinterForge.js"></script></head>'
        '<body id="mainBody" onload="setTimeout(function(){Cinter.Initialize()}, 50)">'
        '<div data-workspace-switcher></div><div data-workspace-container></div></body></html>')
    document = DESKTOP.compose_desktop(tmp_path, REPO / 'webapp', 'fixture', 'mac').decode()
    requested = []
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=executable, args=['--no-sandbox'])
        try:
            page = browser.new_page()
            def route_resource(route):
                from urllib.parse import urlsplit
                url = urlsplit(route.request.url)
                requested.append((url.port, url.path))
                if url.path == '/':
                    route.fulfill(content_type='text/html', body=document)
                elif url.path == '/Code/CinterForge.js':
                    route.fulfill(content_type='application/javascript',
                                  body=(WEBAPP / 'static/Code/CinterForge.js').read_text())
                else:
                    route.abort('connectionreset')
            page.route('**/*', route_resource)
            try:
                page.goto('http://127.0.0.1:20300/', wait_until='load')
            except playwright.Error as error:
                if 'ERR_BLOCKED_BY_ADMINISTRATOR' in str(error):
                    pytest.skip('Managed browser policy blocks loopback navigation')
                raise
            alert = page.get_by_role('alert')
            assert 'Desktop startup resource load failed' in alert.inner_text()
            assert '/client/CinterForgeAPI.js' in alert.inner_text()
            assert alert.get_by_role('button', name='Reload Desktop').is_visible()
            assert page.evaluate('window.CINTERFORGE_DESKTOP_HOST') is True
            assert page.evaluate('Cinter.Web.enabled') is False
            assert page.evaluate('async () => (await window.CinterForgeDesktopStartup.ready).ok') is False
            assert page.evaluate('Boolean(window.__cinterInitialized)') is False
            assert not any(port == 20383 or path == '/client/CinterForgeDesktopBootstrap.js'
                           for port, path in requested)
        finally:
            browser.close()


@pytest.mark.parametrize('browser_debug', [False, True])
def test_desktop_menu_default(tmp_path, monkeypatch, browser_debug):
    # Exercise the actual server constructor and GET route, without probing
    # credentials, starting a guest, binding the production port or writing
    # outside the temporary developer root.
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeHTTP as http, CinterForgeSessions as sessions
    from runtime import CinterForgeAuthentication as auth, CinterForgeCapabilities as capabilities
    from runtime import CinterForgeHTTPRoutes as routes
    import runtime
    # The map route imports a staged ServerSDK, unrelated to HTML menus.
    monkeypatch.setattr(runtime, 'CinterForgeCraftMasterMap', SimpleNamespace(
        __file__=str(REPO / 'webapp/runtime/CinterForgeCraftMasterMap.py'),
        serve_code_zoomify=lambda *_: False, serve_map_asset=lambda *_: False), raising=False)
    builds = tmp_path / 'Builds'
    builds.mkdir()
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'CinterForge'))
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'developer')
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(builds))
    monkeypatch.setattr(sessions, 'target_platform', lambda: 'mac')
    monkeypatch.setattr(sessions, '_runtime_logs_root', lambda _: tmp_path / 'Logs')
    monkeypatch.setattr(auth, 'LAN_HTTP_PORT', 0)
    monkeypatch.setattr(capabilities, 'detect', lambda: {'assets': False, 'discord': False})
    def no_bedrock():
        raise RuntimeError('No Bedrock fixture')
    monkeypatch.setattr(sessions, '_load_bedrock_manager', no_bedrock)
    server = http.CinterForgeHTTPServer(builds, browser_debug=browser_debug)
    try:
        # The startup burst must fit in the kernel queue even before the
        # serving thread is scheduled (Python 3.11 default is only five).
        import socket
        assert server.request_queue_size >= 128
        connections = []
        try:
            for _ in range(32):
                connections.append(socket.create_connection(('127.0.0.1', server.server_port), timeout=1))
        finally:
            for connection in connections:
                connection.close()
        class Request(routes.CinterForgeHTTPRoutes):
            path = '/api/ui/html-menus'
            def _local(self): return True
            def _lan_logged_in(self): return True
            def _authorized(self): return True
            def _serve_artifact(self, path): return False
            def _json(self, status, body): self.response = (status, body)
        request = Request()
        request.server = server
        request.do_GET()
        assert request.response == (200, {'show': True})
        # Check actual GET responses for every Terminal startup asset, not
        # merely the presence of files or the composition of the HTML. The
        # native shell and the two static owners share this HTTP listener.
        from concurrent.futures import ThreadPoolExecutor
        from http.client import HTTPConnection
        import threading
        from runtime import CinterForgeSettings
        terminal = CinterForgeSettings.ASSETS
        site = DESKTOP.desktop_site(builds)
        site.mkdir(parents=True)
        (site / 'index.html').write_text('<html><head><script src="/Code/CinterForge.js"></script></head>'
            '<body data-workspace-container></body></html>')
        (site / 'Code').mkdir()
        (site / 'Code/CinterForge.js').write_text('/* WebApp owner fixture */')
        worker = threading.Thread(target=server.serve_forever, daemon=True)
        worker.start()
        try:
            def get(path):
                connection = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
                try:
                    connection.request('GET', path, headers={'Cookie': 'cinter_native=' + server.native_cookie})
                    response = connection.getresponse()
                    return response.status, response.read()
                finally:
                    connection.close()
            status, document = get('/')
            assert status == 200 and b'data-cinter-desktop="true"' in document
            parsed = DESKTOP._TerminalDocument()
            parsed.feed((terminal / 'index.html').read_text(encoding='utf-8'))
            paths = ['/css/terminal.css', '/css/card-frames.css',
                     '/client/CinterForgeDesktop.js', *parsed.scripts]
            assert len(paths) == len(set(paths))
            # The WebApp serves its own assets independently from Terminal.
            assert get('/Code/CinterForge.js') == (200, (site / 'Code/CinterForge.js').read_bytes())
            with ThreadPoolExecutor(max_workers=8) as pool:
                for path, result in zip(paths, pool.map(get, paths)):
                    assert result == (200, (terminal / path[1:]).read_bytes()), path
            assert get('/runtime/CinterForgeHTTPRoutes.py')[0] == 404
        finally:
            server.shutdown()
            worker.join(timeout=5)
    finally:
        server.server_close()
        server.log.close()


def test_browser_debug_menu_survives_workspace_switch(tmp_path):
    # Optional rendered-browser check using the real Terminal markup, adapter,
    # menu catalog and CSS. The WebApp shell and backend are fixture boundaries.
    import re
    import shutil
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable:
        pytest.skip('Chromium not installed')
    (tmp_path / 'index.html').write_text('''<html><head></head><body id="mainBody">
        <header id="appHeader" data-app-header>
          <button class="appHeader__brand">Terminal</button>
          <section class="appHeader__workspace-panel" hidden></section>
          <div class="appHeader__global-actions"><button id="ProfileButton">Profile</button></div>
        </header>
        <div data-workspace-switcher data-workspace-switcher-style="label-group"></div>
        <div id="workspace" data-workspace-container></div></body></html>''')
    terminal = REPO / 'webapp'
    catalog = json.loads((terminal / 'data/application_menus.json').read_text())
    css = terminal / 'css/terminal.css'
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=executable, args=['--no-sandbox'])
        try:
            page = browser.new_page(viewport={'width': 1200, 'height': 800})
            # Do not execute unrelated full-stack session startup in this fixture.
            for debug in (False, True):
                html = DESKTOP.compose_desktop(tmp_path, terminal, 'fixture', 'mac', browser_debug=debug).decode()
                html = re.sub(r'<script\b[^>]*>.*?</script>|<link\b[^>]*>', '', html, flags=re.S | re.I)
                page.goto('about:blank')
                page.set_content(html)
                page.evaluate('catalog => { window.fetch = async () => new Response(JSON.stringify(catalog)); }', catalog)
                page.add_style_tag(content=':root{--app-header-height:64px} body{margin:0} '
                                           '#appHeader[data-app-header]{position:relative;z-index:6000;display:flex;height:var(--app-header-height)} '
                                           '#appHeader[data-app-header] .appHeader__global-actions{margin-left:auto} '
                                           '#appHeader[data-app-header] .appHeader__global-actions > #ProfileButton{position:static;inset:auto} '
                                           '[data-workspace-switcher]{position:fixed;top:4px;height:48px} '
                                           '#workspace{position:absolute;top:0;bottom:2rem} '
                                           '@media(max-width:720px){#appHeader[data-app-header] .appHeader__workspace-panel{position:fixed;top:72px;max-height:calc(100vh - 88px)}}')
                page.add_style_tag(path=css)
                page.add_script_tag(path=terminal / 'client/CinterForgeDesktopBootstrap.js')
                page.add_script_tag(path=terminal / 'client/CinterForgeDesktop.js')
                page.evaluate("""() => { window.Cinter = {gDesktopEntitlementTest: false}; window.CinterForgeClientState = {
                    $: id => document.getElementById(id), platform: 'mac', ownerURL: path => path,
                    CODE_MENU_NAMES: [], titleMenus: [], nativeEvent: async () => {},
                    api: async () => ({folders_ready: true})
                }; }""")
                page.add_script_tag(path=terminal / 'client/CinterForgeMenus.js')
                page.evaluate('CinterForgeClientState.initializeApplicationMenus()')
                menu = page.locator('#code-menu-zone')
                assert menu.locator(':scope > details > summary').all_text_contents() == [row['name'] for row in catalog]
                assert page.locator('#code-menu-zone').count() == 1
                # The same application menu must be mounted in native Mac and browser debug.
                assert page.locator('html[data-cinter-global-menu="true"]').count() == 1
                assert page.locator('#cinter-browser-menu #code-menu-zone').count() == 1
                assert menu.is_visible()
                page.evaluate("window.CinterMenuDispatch = action => { window.lastMenuAction = action; }")
                for width in (1200, 480):
                    page.set_viewport_size({'width': width, 'height': 800})
                    page.wait_for_function("""() => document.querySelector('[data-workspace-switcher]').getBoundingClientRect().top >=
                        document.querySelector('#cinter-browser-menu').getBoundingClientRect().bottom""")
                    page.evaluate('CinterForgeDesktop.setVisible(true)')
                    # The contextual app header is a separate mount from the legacy switcher.
                    # Verify the entire row and native session clear the actual menu height.
                    page.wait_for_function("""() => {
                        const menu = document.getElementById('cinter-browser-menu').getBoundingClientRect();
                        const header = document.getElementById('appHeader').getBoundingClientRect();
                        const session = document.getElementById('cinter-native-workspaces').getBoundingClientRect();
                        const workspace = document.getElementById('workspace').getBoundingClientRect();
                        return Math.abs(header.top - menu.bottom) < 1 &&
                            Math.abs(session.top - header.bottom) < 1 &&
                            Math.abs(workspace.top - menu.bottom) < 1 &&
                            (innerWidth > 720 || Math.abs(parseFloat(getComputedStyle(document.querySelector('.appHeader__workspace-panel')).top) - menu.bottom - 72) < 1);
                    }""", timeout=2000)
                    page.evaluate('CinterForgeDesktop.setVisible(false)')
                    assert menu.is_visible()
                    menu.locator(':scope > details > summary').first.click()
                    panel = menu.locator(':scope > details[open] > .terminal-menu-list').first
                    assert panel.is_visible()
                    panel.get_by_role('button', name='Open Folder…', exact=True).click()
                    assert page.evaluate('window.lastMenuAction') == 'code:cinterforge.openFolder'
                    page.evaluate('CinterForgeClientState.closeApplicationMenus()')
                    page.evaluate('CinterForgeDesktop.setVisible(true)')
                    assert menu.is_visible()
                # Exercise actual native Code mount geometry at both widths.
                # The editor content is a fixture; this tests its enclosing iframe.
                page.evaluate("""() => {
                    document.getElementById('terminal-screen').hidden = true;
                    document.getElementById('terminal-keys').hidden = true;
                    const view = document.getElementById('computer-view');
                    view.hidden = false;
                    document.getElementById('computer-frame').hidden = true;
                    const frame = document.createElement('iframe');
                    frame.id = 'codeoss-frame';
                    frame.srcdoc = '<html><body style="margin:0">Code layout fixture</body></html>';
                    view.appendChild(frame);
                }""")
                for width in (1200, 480):
                    page.set_viewport_size({'width': width, 'height': 800})
                    page.wait_for_function("""() => {
                        const a = document.getElementById('computer-view').getBoundingClientRect();
                        const b = document.getElementById('codeoss-frame').getBoundingClientRect();
                        return a.width > 0 && a.height > 0 && Math.abs(a.width-b.width) < 1 &&
                            Math.abs(a.height-b.height) < 1 && Math.abs(a.top-b.top) < 1 && Math.abs(a.left-b.left) < 1;
                    }""")
                page.evaluate("CinterForgeDesktop.setVisible(false)")
                assert not page.locator('#codeoss-frame').is_visible()
                page.evaluate("CinterForgeDesktop.setVisible(true)")
                assert page.locator('#codeoss-frame').is_visible()
                page.evaluate("document.documentElement.dataset.htmlMenus = 'hide'")
                assert not menu.is_visible()
                page.wait_for_function("""() => {
                    const header = document.getElementById('appHeader').getBoundingClientRect();
                    const session = document.getElementById('cinter-native-workspaces').getBoundingClientRect();
                    return document.querySelector('[data-workspace-switcher]').getBoundingClientRect().top === 4 &&
                        header.top === 0 && Math.abs(session.top - header.bottom) < 1;
                }""")
                page.evaluate("document.documentElement.dataset.htmlMenus = 'show'")
                assert menu.is_visible()
                page.wait_for_function("""() => {
                    const menu = document.getElementById('cinter-browser-menu').getBoundingClientRect();
                    return Math.abs(document.getElementById('appHeader').getBoundingClientRect().top - menu.bottom) < 1;
                }""")
        finally:
            browser.close()


class Handler:
    def __init__(self, path, *, native=True, origin=None, host='127.0.0.1:20300'):
        self.path = path
        self.headers = {'Host': host}
        if origin is not None:
            self.headers['Origin'] = origin
        self.rfile = io.BytesIO()
        self.native = native
        self.response = None
        self.calls = []
        self.server = SimpleNamespace(server_port=20300, card_service=SimpleNamespace(request=self.request, open_response=self.open_response),
                                      log_event=lambda message: None)

    def _native_if_display(self):
        return self.native

    def request(self, method, target, **kwargs):
        self.calls.append((method, target))
        return 200, 'application/json', b'{"test":true}'

    def open_response(self, method, target, **kwargs):
        from contextlib import nullcontext
        self.calls.append((method, target))
        body = io.BytesIO(b'{"test":true}')
        return nullcontext(SimpleNamespace(status=200, read=body.read,
            getheader=lambda name: {'Content-Type': 'application/json', 'Content-Length': '13'}.get(name)))

    def send_response(self, status):
        self.response = (status, None)
        self.response_headers = {}
        self.wfile = io.BytesIO()

    def send_header(self, name, value):
        self.response_headers[name] = value

    def end_headers(self):
        pass

    def _json(self, status, body):
        self.response = (status, body)

    def _send(self, status, data, content_type):
        self.response = (status, data)


@pytest.mark.parametrize('path,kwargs', [
    ('/card-service/gallery?folder=Cards', {'native': False}),
    ('/card-service/gallery?folder=Cards', {'host': 'example.org:20300'}),
    ('/card-service/gallery?folder=Cards', {'origin': 'https://example.org'}),
    ('/card-service/cinter/file?path=/etc/passwd', {}),
    ('/cinter/file?url=http://127.0.0.1/', {}),
    ('/cinter/file?ref=PlugIns/../../private', {}),
    ('/card-service/user?/Cards/../private', {}),
    ('/card-service/automation/installed-plugins?force=true', {}),
    ('/card-service/unknown', {}),
])
def test_proxy_rejects_before_dispatch(path, kwargs, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / "webapp"))
    handler = Handler(path, **kwargs)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.response[0] in (400, 403)
    assert not handler.calls


@pytest.mark.parametrize('path,target', [
    ('/card-service/Code/Workspaces/app_mode.json?mode=Desktop', '/Code/Workspaces/app_mode.json?mode=Desktop'),
    ('/card-service/gallery?folder=Cards', '/gallery?folder=Cards'),
    ('/card-service/user?/Cards/Example/Example.jpg', '/cinter/file?ref=Cards%2FExample%2FExample.jpg'),
    ('/cinter/file?ref=PlugIns/Templates/Example.jpg', '/cinter/file?ref=PlugIns%2FTemplates%2FExample.jpg'),
    ('/cinter/file?ref=Catalog/cinterforge_catalog_metadata.json', '/cinter/file?ref=Catalog%2Fcinterforge_catalog_metadata.json'),
    ('/cinter/file?ref=repo:Catalog/Packs/PACK-CINTER.jpg', '/cinter/file?ref=Catalog%2FPacks%2FPACK-CINTER.jpg'),
    ('/api/v1/virtual-folders', '/api/v1/virtual-folders'),
    ('/api/v1/virtual-folders/favorites', '/api/v1/virtual-folders/favorites'),
])
def test_proxy_dispatches_real_route_contract(path, target):
    handler = Handler(path)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.calls == [('GET', target)]
    assert handler.response[0] == 200


@pytest.mark.parametrize('method,requested,status,expected_range,expected', [
    ('GET', 'bytes=0-3', 206, 'bytes 0-3/10', b'abcd'),
    ('GET', 'bytes=-3', 206, 'bytes 7-9/10', b'hij'),
    ('GET', 'bytes=10-', 416, 'bytes */10', b''),
    ('HEAD', None, 200, None, b''),
])
def test_card_proxy_preserves_range_transport(method, requested, status, expected_range, expected, monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeCardService import CinterForgeCardService
    from runtime.CinterForgeHTTPAuthorization import byte_range, range_headers
    data = b'abcdefghij'
    calls = []
    class Upstream(BaseHTTPRequestHandler):
        def do_GET(self):
            calls.append((self.command, self.path, self.headers.get('Range'), self.headers.get('X-CPH-Token')))
            code, start, count = byte_range(self.headers.get('Range') if self.command == 'GET' else None, len(data))
            self.send_response(code)
            self.send_header('Content-Type', 'image/jpeg')
            self.send_header('Content-Length', str(count))
            self.send_header('ETag', '"fixture"')
            range_headers(self, code, start, count, len(data))
            self.end_headers()
            if self.command == 'GET': self.wfile.write(data[start:start+count])
        do_HEAD = do_GET
    with ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as upstream:
        thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        thread.start()
        try:
            service = CinterForgeCardService.__new__(CinterForgeCardService)
            service._init_http_pool()
            service._token = 'test-private-owner'
            service._port = upstream.server_port
            service.check_running = lambda: None
            handler = Handler('/cinter/file?ref=repo%3ABuilds%2FPlugIns%2FPacks%2FPACK-CINTER-Agatha-Assistant.jpg')
            handler.server.card_service = service
            if requested is not None: handler.headers['Range'] = requested
            assert DESKTOP.proxy_card_service(handler, method)
            assert handler.response[0] == status
            assert handler.response_headers['Accept-Ranges'] == 'bytes'
            assert handler.response_headers.get('Content-Range') == expected_range
            assert handler.response_headers['ETag'] == '"fixture"'
            assert handler.wfile.getvalue() == expected
            assert calls == [(method, '/cinter/file?ref=PlugIns%2FPacks%2FPACK-CINTER-Agatha-Assistant.jpg', requested, 'test-private-owner')]
        finally:
            upstream.shutdown(); thread.join(timeout=5)


def test_card_service_reuses_completed_http_connections(monkeypatch):
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeCardService import CinterForgeCardService
    peers = []
    class Upstream(BaseHTTPRequestHandler):
        protocol_version = 'HTTP/1.1'
        def do_POST(self):
            peers.append((self.client_address, self.path, self.headers['X-CPH-Token']))
            assert self.rfile.read(int(self.headers['Content-Length'])) == b'fixture'
            self.send_response(200)
            self.send_header('Content-Type','text/plain')
            self.send_header('Content-Length','5')
            self.end_headers()
            self.wfile.write(b'saved')
    with ThreadingHTTPServer(('127.0.0.1', 0), Upstream) as upstream:
        thread = threading.Thread(target=upstream.serve_forever, daemon=True)
        thread.start()
        service = CinterForgeCardService.__new__(CinterForgeCardService)
        service._init_http_pool()
        service._port = upstream.server_port
        service._token = 'fixture-owner'
        service.check_running = lambda: None
        try:
            for _ in range(20):
                assert service.request('POST','/saveCard',body=b'fixture') == (200,'text/plain',b'saved')
            assert len(peers) == 20 and len({peer[0] for peer in peers}) == 1
            assert all(peer[2] == 'fixture-owner' for peer in peers)
            # An abandoned body cannot go back into the pool.
            with service.open_response('POST','/saveCard',body=b'fixture'):
                pass
            assert not service._http_idle
            assert service.request('POST','/saveCard',body=b'fixture')[2] == b'saved'
            assert peers[-1][0] != peers[0][0]
        finally:
            service._close_http_pool()
            upstream.shutdown(); thread.join(timeout=5)


def test_native_card_save_proxy_retains_actual_error():
    from contextlib import contextmanager
    handler = Handler('/card-service/saveCard?fixture', origin='http://127.0.0.1:20300')
    handler.headers['Content-Type'] = 'multipart/form-data; boundary=test'
    handler.headers['Content-Length'] = '7'
    handler.rfile = io.BytesIO(b'fixture')
    @contextmanager
    def open_response(method, path, **kwargs):
        assert method == 'POST' and path == '/saveCard?fixture'
        assert kwargs['timeout'] == 180 and kwargs['body'] == b'fixture'
        yield SimpleNamespace(status=422, read=lambda: b'Actual save error', getheader=lambda name: 'text/plain')
    handler.server.card_service.open_response = open_response
    assert DESKTOP.proxy_card_service(handler, 'POST')
    assert handler.response == (422, b'Actual save error')


@pytest.mark.parametrize('route', ['/cinter.conversation.list', '/cinter.conversation.load',
                                   '/cinter.conversation.save', '/rag.status'])
def test_native_conversation_routes_require_exact_origin(route):
    for kwargs in ({'native': False}, {'origin': 'http://127.0.0.1:20330'}, {},
                   {'origin': 'http://127.0.0.1:20300', 'host': 'example.org:20300'}):
        handler = Handler(route, **kwargs)
        assert DESKTOP.proxy_card_service(handler, 'POST')
        assert handler.response[0] == 403 and not handler.calls
    handler = Handler(route, origin='http://127.0.0.1:20300')
    assert DESKTOP.proxy_card_service(handler, 'POST')
    assert handler.calls == [('POST', route)]
    assert handler.response[0] == 200
    handler = Handler(route + '?command=other', origin='http://127.0.0.1:20300')
    assert DESKTOP.proxy_card_service(handler, 'POST')
    assert handler.response[0] == 400 and not handler.calls


@pytest.mark.parametrize('route', ['/chat', '/title'])
def test_native_forge_text_generation_route(route):
    path = '/card-service' + route + '?prompt=fixture'
    handler = Handler(path, native=False)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.response[0] == 403 and not handler.calls
    handler = Handler(path, origin='http://127.0.0.1:20300')
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.calls == [('GET', route + '?prompt=fixture')]
    assert handler.response[0] == 200


def test_native_asset_root_without_devtools(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.assets.CinterForgeAssetViews import root_for_state
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'CinterForge'))
    monkeypatch.delenv('CINTERFORGE_DESKTOP_USER_DATA_ROOT', raising=False)
    monkeypatch.delenv('CINTERFORGE_ASSETS_ROOT', raising=False)
    assert root_for_state(tmp_path / 'Builds') == tmp_path / 'CinterForge/Assets'
    assert not (tmp_path / 'Builds').exists()
    assert not (tmp_path / 'CinterForge').exists()


def test_native_feature_inventory_route():
    path = '/card-service/native/feature-inventory'
    handler = Handler(path, native=False)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.response[0] == 403 and not handler.calls
    handler = Handler(path)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.calls == [('GET', '/native/feature-inventory')]


@pytest.mark.parametrize('route', ['/card-service/identifire/native-operation',
                                  '/card-service/identifire/native-cache?width=64&height=64',
                                  '/card-service/registryCache'])
def test_identifire_native_writes_are_authenticated(route):
    for kwargs in ({'native': False}, {}, {'origin': 'https://example.org'}):
        handler = Handler(route, **kwargs)
        assert DESKTOP.proxy_card_service(handler, 'POST')
        assert handler.response[0] == 403 and not handler.calls
    handler = Handler(route, origin='http://127.0.0.1:20300')
    assert DESKTOP.proxy_card_service(handler, 'POST')
    assert handler.calls == [('POST', route.removeprefix('/card-service'))]
    assert handler.response[0] == 200


def test_identifire_recognizers_require_installed_template(tmp_path):
    module = load_module('identifire', REPO.parent / 'CinterForgeServer/cf/io/CinterIdentifire.py')
    for name in ('UCREG-MAGIC', 'UCREG-POKEMON', 'UCREG-YUGIOH'):
        (tmp_path / (name + '.jpg')).write_bytes(b'template fixture')
    receipt = {'selected_templates': ['UCREG-MAGIC.jpg'], 'entries': [
        {'payload_installed': True, 'template_dests': ['UCREG-POKEMON.jpg']},
        {'payload_installed': False, 'template_dests': ['UCREG-YUGIOH.jpg']}]}
    assert module.installed_recognizers(tmp_path, receipt) == ['UCREG-SCRY', 'UCREG-PTCG']
    (tmp_path / 'UCREG-MAGIC.jpg').unlink()
    assert module.installed_recognizers(tmp_path, receipt) == ['UCREG-PTCG']


def test_native_chat_stream_preserves_events():
    from contextlib import contextmanager
    handler = Handler('/cinter.chat', origin='http://127.0.0.1:20300')
    handler.headers['Content-Type'] = 'application/json'
    handler.rfile = io.BytesIO(b'{}')
    handler.headers['Content-Length'] = '2'
    chunks = iter([b'@@HOPE@@{"type":"text"}\n', b'@@HOPE@@{"type":"done"}\n', b''])
    headers = {}
    handler.send_response = lambda status: headers.update(status=status)
    handler.send_header = lambda key, value: headers.update({key: value})
    handler.end_headers = lambda: None
    handler.wfile = io.BytesIO()

    @contextmanager
    def open_response(method, target, **kwargs):
        assert method == 'POST' and target == '/cinter.chat'
        assert kwargs['body'] == b'{}'
        yield SimpleNamespace(status=200, getheader=lambda name: 'text/plain',
                              read1=lambda size: next(chunks))

    handler.server.card_service.open_response = open_response
    assert DESKTOP.proxy_card_service(handler, 'POST')
    assert handler.wfile.getvalue() == b'@@HOPE@@{"type":"text"}\n@@HOPE@@{"type":"done"}\n'
    assert headers['status'] == 200 and headers['Connection'] == 'close'
    assert handler.close_connection
    assert not handler.calls


def test_native_projects_catalog_uses_workspace_without_exposing_paths(tmp_path):
    import threading
    projects = [tmp_path / 'STORY-Zork-I', tmp_path / 'STORY-Dracula', tmp_path / 'STORY-Zork-I']
    owner = SimpleNamespace(code_workspace=SimpleNamespace(lock=threading.RLock(),
                                                           _story_projects=lambda: projects))
    result = DESKTOP.desktop_project_catalog(owner)
    assert [row['story_id'] for row in result['projects']] == ['STORY-Dracula', 'STORY-Zork-I']
    assert str(tmp_path) not in json.dumps(result)


def test_native_story_packs_open_built_outputs_only(tmp_path, monkeypatch):
    import threading
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgePreview import resolve_preview
    story = tmp_path / 'STORY-Example'
    game = story / 'Game'
    site = story / 'Site'
    game.mkdir(parents=True)
    site.mkdir()
    (game / 'manifest.json').write_text(json.dumps({'schema': 'cinterforge.if.packs.v4',
        'kind': 'playable-pack', 'story_id': story.name, 'entry': 'index.html', 'title': 'Example', 'author': 'Test'}))
    (game / 'index.html').write_text('<html>Game</html>')
    (game / 'thumbnail.png').write_bytes(b'fixture')
    (site / 'index.html').write_text('<html>Site</html>')
    author_only = tmp_path / 'STORY-Unbuilt'
    author_only.mkdir()
    workspace = SimpleNamespace(lock=threading.RLock(), roots=[('Projects', tmp_path)], html_previews={},
        _story_projects=lambda: [story, author_only],
        _story_project=lambda body: tmp_path / body['story'], _current_story=lambda: story)
    owner = SimpleNamespace(code_workspace=workspace)
    result = DESKTOP.desktop_story_pack_catalog(owner)
    assert [row['title'] for row in result['packs']] == ['Example']
    assert str(tmp_path) not in json.dumps(result)
    assert result['packs'][0]['artwork'] == '/api/collection/story-packs/artwork/STORY-Example'
    assert DESKTOP.desktop_story_pack_artwork(story, game) == game / 'thumbnail.png'
    for mode, expected in [('game', game), ('site', site)]:
        preview = DESKTOP.desktop_story_pack_preview(owner, story.name, mode)
        assert resolve_preview(workspace, preview['url'])[1] == expected / 'index.html'
        active = DESKTOP.desktop_story_pack_preview(owner, None, mode)
        assert resolve_preview(workspace, active['url'])[1] == expected / 'index.html'
    with pytest.raises(FileNotFoundError):
        DESKTOP.desktop_story_pack_preview(owner, author_only.name, 'game')


@pytest.mark.parametrize('target,arch', [('mac', 'arm64'), ('win', 'x64'), ('linux', 'x64')])
def test_missing_owner_artifact_fails_explicitly(tmp_path, target, arch):
    with pytest.raises(FileNotFoundError, match=f'{target}/{arch}/CinterEnv.zip'):
        STAGE.stage_card_service(tmp_path, target, arch, tmp_path / 'CardService')
    assert not (tmp_path / 'CardService').exists()


def test_stage_rejects_invalid_environment(tmp_path):
    archive = tmp_path / 'Applications/CinterForgeServer/Staged/0.1.0/Environments/linux/x64/CinterEnv.zip'
    archive.parent.mkdir(parents=True)
    member = 'python/bin/python'
    with zipfile.ZipFile(archive, 'w') as output:
        info = zipfile.ZipInfo(member)
        info.external_attr = 0o100755 << 16
        output.writestr(info, b'not the verified interpreter')
        output.writestr('manifest.json', json.dumps({
            'schema': 'cinterforge.python-environment.candidate.v1', 'version': '0.1.0',
            'profile': 'CinterEnv', 'inputs': {'platform': 'linux', 'arch': 'x64'},
            'files': {member: {'sha256': hashlib.sha256(b'wrong').hexdigest(),
                               'size': len(b'not the verified interpreter'), 'mode': 0o755}}}))
    with pytest.raises(RuntimeError, match='hash mismatch'):
        STAGE.stage_card_service(tmp_path, 'linux', 'x64', tmp_path / 'CardService')
    assert not (tmp_path / 'CardService').exists()


def _flattened_qt_framework(app):
    import plistlib
    import shutil

    framework = app / 'Contents/Resources/Builds/CardService/python/pymeshlab/Frameworks/QtCore.framework'
    version = framework / 'Versions/5'
    (version / 'Resources').mkdir(parents=True)
    (version / 'QtCore').write_bytes(b'\xcf\xfa\xed\xfe' + b'framework test bytes')
    (version / 'QtCore').chmod(0o755)
    (version / 'Resources/Info.plist').write_bytes(plistlib.dumps({'CFBundleExecutable': 'QtCore'}))
    (version / 'Resources/data.txt').write_bytes(b'framework resources')
    shutil.copytree(version, framework / 'Versions/Current')
    shutil.copytree(version / 'Resources', framework / 'Resources')
    shutil.copy2(version / 'QtCore', framework / 'QtCore')
    return framework


@pytest.mark.skipif(os.name == 'nt', reason='macOS framework links require POSIX symlinks')
def test_mac_framework_layout_and_signing_targets(tmp_path):
    from host.mac.mac_app import (restore_framework_layouts, framework_link_inventory,
                                 _nested_signing_targets)

    app = tmp_path / 'Terminal.app'
    framework = _flattened_qt_framework(app)
    loose = app / 'Contents/Resources/libexample.dylib'
    loose.write_bytes(b'\xcf\xfa\xed\xfe' + b'loose code')
    vm = app / 'Contents/Resources/CinterBDSVM'
    vm.write_bytes(b'\xcf\xfa\xed\xfe' + b'VM code')
    assert restore_framework_layouts(app) == [framework]
    assert restore_framework_layouts(app) == [framework]  # already canonical
    links = framework_link_inventory(app)
    assert len(links) == 3
    assert os.readlink(framework / 'Versions/Current') == '5'
    assert os.readlink(framework / 'QtCore') == 'Versions/Current/QtCore'
    assert set(_nested_signing_targets(app, [framework], vm)) == {framework, loose}



@pytest.mark.skipif(os.name == 'nt', reason='macOS framework links require POSIX symlinks')
def test_mac_framework_flattened_inventory_roundtrip(tmp_path):
    from host.mac.mac_app import restore_framework_layouts, framework_link_inventory
    from host.lifecycle import universal_package as up
    from host.lifecycle import unpacked_release as release

    builds = tmp_path / 'Builds'
    app = builds / up.APP_ROOTS['mac']
    framework = _flattened_qt_framework(app)
    restore_framework_layouts(app)
    links = framework_link_inventory(app)
    # The existing collector still emits only ordinary file bytes. Unpacked
    # Stage must reconstitute the exact native links before checking signatures.
    inventory = {}
    for name, source in up._files_under(app, app.name).items():
        assert not source.is_symlink()
        inventory[name] = {'source': str(source), 'sha256': release._sha(source),
                           'bytes': source.stat().st_size, 'stat': release._stat(source),
                           'mode': up._release_file_mode(name, source)}
    root = tmp_path / 'Installed'
    root.mkdir()
    # This fixture checks filesystem operations, not the macOS signature.
    # Native macOS verification is covered by the real installed smoke test.
    candidate = root / app.name
    for name, record in inventory.items():
        release._copy_verified(Path(record['source']), root / name, record)
    restore_framework_layouts(candidate)
    assert framework_link_inventory(candidate) == links
    assert release._installed_state(root, inventory, framework_links=links)
    assert release._check_stage_files(root, inventory, 'mac', framework_links=links) is None
    alias = candidate / (framework / 'QtCore').relative_to(app)
    alias.unlink()
    alias.write_bytes((framework / 'QtCore').read_bytes())
    assert release._installed_state(root, inventory, framework_links=links) is None
    with pytest.raises(RuntimeError, match='topology differs'):
        release._check_stage_files(root, inventory, 'mac', framework_links=links)


@pytest.mark.skipif(os.name == 'nt', reason='macOS framework links require POSIX symlinks')
@pytest.mark.parametrize('problem', ['conflicting', 'multiple-versions', 'external-link'])
def test_mac_framework_rejects_unsafe_or_ambiguous_input(tmp_path, problem):
    from host.mac.mac_app import restore_framework_layouts

    app = tmp_path / 'Terminal.app'
    framework = _flattened_qt_framework(app)
    if problem == 'conflicting':
        (framework / 'Resources/data.txt').write_bytes(b'different data')
        match = 'Conflicting flattened framework member'
    elif problem == 'multiple-versions':
        (framework / 'Versions/6').mkdir()
        match = 'Expected one concrete framework version'
    else:
        (framework / 'QtCore').unlink()
        (framework / 'QtCore').symlink_to(tmp_path / 'outside')
        match = 'Unsafe Mac application link'
    with pytest.raises(RuntimeError, match=match):
        restore_framework_layouts(app)



@pytest.mark.skipif(os.name == 'nt', reason='macOS framework links require POSIX symlinks')
@pytest.mark.parametrize('same_code', [True, False])
def test_mac_framework_independent_signatures(tmp_path, monkeypatch, same_code):
    from host.mac import mac_app

    app = tmp_path / 'Terminal.app'
    framework = _flattened_qt_framework(app)
    canonical = framework / 'Versions/5/QtCore'
    alias = framework / 'QtCore'
    original = canonical.read_bytes()
    canonical.write_bytes(original + b'|signature A')
    alias.write_bytes((original if same_code else original + b'changed code') + b'|signature B')
    (framework / 'Versions/Current/QtCore').write_bytes(original + b'|signature C')
    # Exercise the real filesystem comparison/restore path using an Apple-tool
    # double; the native signing test below exercises actual Mach-O signatures.
    def strip_signature(source, destination):
        destination.write_bytes(source.read_bytes().split(b'|signature')[0])

    monkeypatch.setattr(mac_app, '_unsigned_framework_copy', strip_signature)
    scratch = tmp_path / 'Intermediates'
    with pytest.raises(RuntimeError, match='Conflicting flattened framework member'):
        mac_app.restore_framework_layouts(app)  # installed Stage is byte-strict
    if same_code:
        assert mac_app.restore_framework_layouts(app, signature_scratch=scratch) == [framework]
        assert alias.is_symlink()
        assert canonical.read_bytes() == original + b'|signature A'
        assert alias.read_bytes() == canonical.read_bytes()
    else:
        with pytest.raises(RuntimeError, match='Canonical member:'):
            mac_app.restore_framework_layouts(app, signature_scratch=scratch)
        assert not alias.is_symlink()
        assert alias.read_bytes().endswith(b'changed code|signature B')
    assert not list(scratch.iterdir())


@pytest.mark.skipif(os.sys.platform != 'darwin', reason='requires native Apple signing tools')
def test_mac_framework_native_signature_normalization(tmp_path):
    import shutil
    from host.mac import mac_app

    app = tmp_path / 'Terminal.app'
    framework = _flattened_qt_framework(app)
    canonical = framework / 'Versions/5/QtCore'
    source = tmp_path / 'Fixture.c'
    source.write_text('int framework_fixture(void) { return 42; }\n')
    first = tmp_path / 'Canonical.dylib'
    second = tmp_path / 'Alias.dylib'
    subprocess.run(['/usr/bin/clang', '-dynamiclib', str(source), '-o', str(first)],
                   check=True)
    shutil.copy2(first, second)
    # Sign the two standalone Mach-O copies before putting them in a bundle.
    for binary, identifier in ((first, 'com.cinterforge.fixture.a'),
                               (second, 'com.cinterforge.fixture.b')):
        subprocess.run(['/usr/bin/codesign', '--force', '--sign', '-', '--identifier',
                        identifier, str(binary)], check=True)
    alias = framework / 'QtCore'
    shutil.copy2(first, canonical)
    shutil.copy2(second, alias)
    shutil.copy2(alias, framework / 'Versions/Current/QtCore')
    assert alias.read_bytes() != canonical.read_bytes()
    signed_canonical = canonical.read_bytes()
    assert mac_app.restore_framework_layouts(
        app, signature_scratch=tmp_path / 'Intermediates') == [framework]
    assert alias.is_symlink() and alias.read_bytes() == signed_canonical


def test_dynamic_session_adapter():
    subprocess.run(['node', str(REPO / 'host/lifecycle/test_desktop_sessions.js')], check=True)


@pytest.mark.parametrize('developer', [False, True])
def test_card_service_uses_explicit_mac_owner_artifact(tmp_path, monkeypatch, developer):
    builds = tmp_path / 'Builds'
    builds.mkdir()
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'developer' if developer else 'installed')
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(builds))
    owner = SimpleNamespace(builds=builds, system='mac')
    root = builds
    if developer:
        root = builds / DESKTOP.DEV_ROOT
    manifest = root / 'CardService/launch.json'
    manifest.parent.mkdir(parents=True)
    launch = {'schema': 'cinterforge.desktop-card-service.v1',
              'interpreter': 'CardService/python/bin/cinter-python',
              'entrypoint': 'CardService/Application/CinterCore.py'}
    manifest.write_text(json.dumps(launch))
    assert DESKTOP.card_service_launch_contract(owner) == [
        (root.relative_to(builds) / launch[name]).as_posix()
        for name in ('interpreter', 'entrypoint')]
    manifest.unlink()
    with pytest.raises(FileNotFoundError, match='launch.json'):
        DESKTOP.card_service_launch_contract(owner)


def test_card_service_real_child_error_is_not_hidden(tmp_path):
    import sys
    import os
    service = load_module('card_service', REPO / 'webapp/runtime/CinterForgeCardService.py')
    logs = []
    with pytest.raises(RuntimeError, match='missing dependency for startup') as raised:
        service.CinterForgeCardService(
            [sys.executable, '-u', '-c',
             'import sys; token = sys.stdin.readline().strip(); '
             'print("missing dependency for startup", token); sys.exit(7)'],
            cwd=tmp_path, env=os.environ.copy(), startup_timeout=5, log=logs.append)
    assert 'exit 7' in str(raised.value)
    assert '[redacted]' in str(raised.value)
    assert logs and 'missing dependency for startup [redacted]' in logs[0]


def test_hosted_admin_opens_full_secure_console(tmp_path):
    """Real shell navigation, with a substitute for the macOS native view only."""
    import shutil
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable: pytest.skip('Chromium unavailable')
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=executable, args=['--no-sandbox'], timeout=10000)
        try:
            page=browser.new_page(viewport={'width':1200,'height':800})
            page.set_default_timeout(5000)
            page.set_content('<style>iframe{display:block;width:900px;height:600px;border:0}</style><div id="workspace"></div>')
            page.add_script_tag(path=WEBAPP/'static/Code/CinterForge.js')
            page.evaluate("""()=>{
                window.CINTERFORGE_DESKTOP_HOST=true;
                window.hostedAdminCalls=[]; window.externalCalls=[];
                window.cinterConnect=async request=>{externalCalls.push(request);return 'window-opened';};
                window.open=(...args)=>externalCalls.push(args);
                window.cinterHostedAdmin=async request=>{hostedAdminCalls.push(request);return 'ok';};
                Cinter.Web={enabled:false}; Cinter._workspaceNavigation=1;
                window.fetch=async()=>({ok:true,json:async()=>({kind:'craftmaster-admin',url:'http://127.0.0.1:20330/admin/',request_id:'fixture'})});
            }""")
            page.route('http://127.0.0.1:20330/**',lambda route:route.fulfill(content_type='text/html',body='<html><body>Existing local world inventory</body></html>'))
            page.evaluate("Cinter.RenderSharedWorkspace({name:'Publish'},1)")
            frame=page.locator('iframe');frame.wait_for()
            page.evaluate("""()=>{
                window.worldMessage=(data,origin='http://127.0.0.1:20330')=>dispatchEvent(new MessageEvent('message',{source:document.querySelector('iframe').contentWindow,origin,data:{type:'cinterforge-admin-world',...data}}));
                worldMessage({online_selected:true,online_host:'93.184.216.34',admin:'https://93.184.216.34/admin/',website:'http://93.184.216.34:20330/',game:'http://93.184.216.34:20330/',map:'http://93.184.216.34:20330/atlas/'+'a'.repeat(24)+'/Worlds/Candlewood/Candlewood.htm'},'https://untrusted.example');
            }""")
            admin=page.get_by_role('button',name='Admin',exact=True)
            assert admin.get_attribute('title')=='Local CraftMaster Admin'
            page.evaluate("""()=>worldMessage({online_selected:true,online_host:'93.184.216.34',admin:'https://wrong.example/admin/'})""")
            assert admin.is_disabled()
            page.evaluate("""()=>worldMessage({online_selected:true,online_host:'93.184.216.34',admin:'https://93.184.216.34/admin/',website:'http://93.184.216.34:20330/',game:'http://93.184.216.34:20330/',map:'http://93.184.216.34:20330/atlas/'+'a'.repeat(24)+'/Worlds/Candlewood/Candlewood.htm'})""")
            assert admin.is_enabled()
            assert page.get_by_role('button',name='Map',exact=True).is_enabled()
            assert page.get_by_role('button',name='Site',exact=True).is_disabled()
            assert page.get_by_role('button',name='Game',exact=True).is_disabled()
            admin.click()
            page.wait_for_function("hostedAdminCalls.some(c=>c.action==='show')")
            calls=page.evaluate('window.hostedAdminCalls')
            show=next(c for c in calls if c['action']=='show')
            assert show['url']=='https://93.184.216.34/admin/'
            assert show['width']>0 and show['height']>0
            assert admin.get_attribute('aria-pressed')=='true'
            assert frame.get_attribute('src').startswith('http://127.0.0.1:20330/admin/')
            assert page.evaluate('window.externalCalls')==[]
            assert len(browser.contexts[0].pages)==1
            page.evaluate("document.body.setAttribute('data-settings-panel-open','true')")
            page.wait_for_function("hostedAdminCalls.at(-1).action==='hide'")
            page.evaluate("document.body.removeAttribute('data-settings-panel-open')")
            page.wait_for_function("hostedAdminCalls.at(-1).action==='show'")
            page.get_by_title('CraftMaster Back').click()
            page.wait_for_function("hostedAdminCalls.some(c=>c.action==='inventory')")
            assert frame.evaluate('el=>el.style.opacity')==''
            assert page.evaluate('window.externalCalls')==[]
            page.get_by_title('CraftMaster Forward').click()
            page.wait_for_function("hostedAdminCalls.at(-1).action==='show'")
            page.evaluate('Cinter._craftmasterPaneCleanup()')
            assert page.evaluate('hostedAdminCalls.at(-1).action')=='close'
        finally: browser.close()


def test_native_eval_and_manifest_are_scoped(tmp_path, monkeypatch):
    import sys
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
    from runtime.CinterForgeHTTPRoutes import _webapp_static_file

    def policy(path, desktop_shell):
        headers = {}
        handler = SimpleNamespace(path=path, wfile=io.BytesIO(),
            send_response=lambda code: None,
            send_header=lambda key, value: headers.update({key: value}),
            end_headers=lambda: None)
        CinterForgeHTTPAuthorization._send(handler, 200, b'test', 'text/html',
            desktop_shell=desktop_shell)
        return headers['Content-Security-Policy']

    for path in ('/', '/index.html', '/Code/Libs/FileTree/tree.html'):
        assert "'unsafe-eval'" in policy(path, True)
        assert "'unsafe-eval'" not in policy(path, False)
    assert "'unsafe-eval'" not in policy('/blockbench/index.html', True)
    assert "connect-src 'self' data: blob:" in policy('/', True)
    assert "connect-src 'self' data: blob:" not in policy('/', False)
    # The registered world routing accepts both transport contracts. The
    # actual desktop document must permit both, without expanding LAN frames,
    # unrelated native documents, network fetches, or executable origins.
    def directives(path, native):
        return dict((part.split()[0], part.split()[1:])
                    for part in policy(path, native).split(';') if part.strip())
    for path in ('/', '/index.html'):
        rules = directives(path, True)
        for origin in ('http://*:20330',):
            assert origin in rules['frame-src']
            assert all(origin not in rules[key] for key in ('script-src', 'connect-src'))
            assert origin not in directives(path, False)['frame-src']
    assert 'http://*:20330' not in directives('/blockbench/index.html', True)['frame-src']
    assert 'https://*.ucreg.io' not in directives('/blockbench/index.html', True)['frame-src']
    import plistlib
    ats=plistlib.loads((REPO / 'app/build/xcode/Info.plist').read_bytes())['NSAppTransportSecurity']
    assert ats['NSAllowsLocalNetworking'] is True
    assert ats['NSExceptionDomains']['0.0.0.0/0']['NSExceptionAllowsInsecureHTTPLoads'] is True
    assert 'NSAllowsArbitraryLoads' not in ats and 'NSAllowsArbitraryLoadsInWebContent' not in ats
    card = WEBAPP / 'static/Assets/3D/Card'
    for name in ('Card.gltf', 'card.bin', 'hdr_silver_and_gold_nebulae.env'):
        assert _webapp_static_file(WEBAPP / 'static', '/Assets/3D/Card/' + name) == card / name
    assert json.loads((card / 'Card.gltf').read_text())['buffers'][0]['uri'] == 'card.bin'
    (tmp_path / 'private.bin').write_bytes(b'private')
    assert _webapp_static_file(tmp_path, '/private.bin') is None
    manifest = tmp_path / 'site.webmanifest'
    manifest.write_text('{}')
    assert _webapp_static_file(tmp_path, '/site.webmanifest') == manifest
    assert _webapp_static_file(tmp_path, '/runtime/CinterCore.py') is None
    assert 'universes/RandomUniverse.js' not in (
        WEBAPP / 'layouts/partials/loaders/jsCodeFiles.html').read_text()


@pytest.mark.parametrize('layout', ['installed-steam', 'installed-standalone', 'developer'])
def test_packaged_card_service_registry_does_not_require_source_checkout(tmp_path, monkeypatch, layout):
    """Exercise the real launcher environment and copied Server path module.

    The child runs from a package with no sibling Server checkout. The fixture
    deliberately uses the host Python rather than a native CinterEnv archive;
    full service startup remains the installed UI acceptance test's job.
    """
    import os
    import shutil
    import sys
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeCardService import CinterForgeCardService
    from runtime.CinterForgeDesktop import desktop_site

    if layout == 'installed-steam':
        outer = tmp_path / 'CinterForge'
        builds = outer / 'Applications/CinterForge Terminal.app/Contents/Resources/Builds'
        storage = outer
        product = outer
    elif layout == 'installed-standalone':
        builds = tmp_path / 'CinterForge Terminal.app/Contents/Resources/Builds'
        product = tmp_path / 'CinterForge'
        storage = product
    else:
        builds = tmp_path / 'Builds'
        storage = builds
        product = storage
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'CinterForge'))
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE',
                       'developer' if layout == 'developer' else 'installed')
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(builds))
    monkeypatch.delenv('CINTERFORGE_IF_TOOLCHAIN_ROOT', raising=False)
    storage.mkdir(parents=True)
    application = builds / 'CardService/Application'
    module = application / 'cf/io/CinterIO.py'
    module.parent.mkdir(parents=True)
    shutil.copy2(REPO.parent / 'CinterForgeServer/cf/io/CinterIO.py', module)
    (application / 'CinterCore.py').write_text('# Packaged entrypoint fixture\n')
    interpreter = builds / 'CardService/python/bin/python'
    interpreter.parent.mkdir(parents=True)
    interpreter.write_text('fixture interpreter')
    interpreter.chmod(0o755)
    site = desktop_site(builds)
    site.mkdir(parents=True)
    (site / 'index.html').write_text('<html></html>')
    observed = []

    def check_launch(self, command, *, cwd, env, startup_timeout, log=None, pass_fds=()):
        assert '-B' in command and env['PYTHONDONTWRITEBYTECODE'] == '1'
        result = subprocess.run([sys.executable, '-I', '-B', '-c',
            'import sys, json; sys.path.insert(0, sys.argv[1]); '
            'from cf.io import CinterIO as paths; '
            'print(json.dumps([str(paths.cinterforgeRegistryRootPath()), '
            'str(paths.cinterforgeRegistryInputPath())]))', str(application)],
            cwd=cwd, env=env, capture_output=True, text=True, check=True)
        observed.extend(json.loads(result.stdout))

    monkeypatch.setattr(CinterForgeCardService, '__init__', check_launch)
    CinterForgeCardService.launch(builds, interpreter.relative_to(builds).as_posix(),
                                  'CardService/Application/CinterCore.py', storage)
    assert observed == [str(product.resolve() / 'Registry'),
                        str(product.resolve() / 'Registry/Input')]
    assert not (product / 'Registry').exists()  # Resolving a path never writes data.
    assert not (application / 'Registry').exists()


def test_desktop_registry_rejects_missing_or_embedded_storage(tmp_path, monkeypatch):
    paths = load_module('server_paths', REPO.parent / 'CinterForgeServer/cf/io/CinterIO.py')
    builds = tmp_path / 'App/Contents/Resources/Builds'
    builds.mkdir(parents=True)
    monkeypatch.setenv('CINTERFORGE_DESKTOP_APP_ROOT', str(builds))
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'installed')
    monkeypatch.delenv('CINTERFORGE_INSTALL_STORAGE_ROOT', raising=False)
    with pytest.raises(RuntimeError, match='CINTERFORGE_INSTALL_STORAGE_ROOT'):
        paths.cinterforgeRegistryRootPath()
    monkeypatch.setenv('CINTERFORGE_INSTALL_STORAGE_ROOT', str(builds))
    with pytest.raises(RuntimeError, match='outside application resources'):
        paths.cinterforgeRegistryRootPath()
    assert not (builds / 'Registry').exists()
    # Existing source builds must continue to use the sibling warehouse.
    monkeypatch.delenv('CINTERFORGE_DESKTOP_APP_ROOT')
    monkeypatch.delenv('CINTERFORGE_IF_TOOLCHAIN_ROOT', raising=False)
    monkeypatch.delenv('CINTER_BUILDS_ROOT', raising=False)
    assert paths.cinterforgeRegistryRootPath() == REPO.parent / 'Builds/Registry'


def test_native_card_router_does_not_load_maintainer_ifplayer(tmp_path, monkeypatch):
    """Exercise actual HTTP route registration in a checkout-free application.

    Card/image I/O dependencies are explicit test doubles: this test validates
    the production router and native authentication, not image rendering or a
    full native CinterEnv launch. Importing the IF authoring host is a hard test
    failure in native CardService mode, even if no Story files are present.
    """
    import shutil
    import sys

    server = REPO.parent / 'CinterForgeServer'
    application = tmp_path / 'App/Contents/Resources/Builds/CardService/Application'
    io_root = application / 'cf/io'
    io_root.mkdir(parents=True)
    for name in ('CinterHTTP.py', 'CinterLocalHTTP.py', 'CinterLog.py', 'CinterIO.py'):
        shutil.copy2(server / 'cf/io' / name, io_root / name)
    storage = tmp_path / 'State'
    storage.mkdir()
    monkeypatch.setenv('CINTERFORGE_DESKTOP_APP_ROOT', str(application.parents[1]))
    monkeypatch.setenv('CINTERFORGE_INSTALL_STORAGE_ROOT', str(storage))
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'installed')
    monkeypatch.delenv('CINTERFORGE_IF_TOOLCHAIN_ROOT', raising=False)
    script = '''
import asyncio
import importlib.abc
import os
import secrets
import sys
import types
from pathlib import Path

sys.path.insert(0, sys.argv[1])

# Only the heavyweight image/card I/O is doubled. Importing the real router,
# registering routes, binding and authenticating requests use production code.
def unused(*args, **kwargs):
    raise AssertionError("Card I/O is outside the route-registration test")

uci = types.ModuleType("cf.io.CinterUCI")
uci.writeEXIF = unused
files = types.ModuleType("cf.io.CinterFileIO")
files.__getattr__ = lambda name: unused if not name.startswith("__") else None
sys.modules[uci.__name__] = uci
sys.modules[files.__name__] = files

class RejectAuthoringImport(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.startswith("cf.ifserver"):
            raise AssertionError("Card service imported maintainer IF code: " + fullname)

blocker = RejectAuthoringImport()
sys.meta_path.insert(0, blocker)
from cf.io import CinterHTTP
from cf.io.CinterLocalHTTP import start_local_listener
from aiohttp import ClientSession, FormData, web
from PIL import Image
from io import BytesIO

async def fixture_card_read(request):
    return web.json_response({"owner": "cards"})

CinterHTTP.handle_get = fixture_card_read
native_token = secrets.token_urlsafe(36)

async def verify_native():
    app = CinterHTTP._make_app(native_token)
    routes = {resource.canonical for resource in app.router.resources()}
    assert "/ifplayer/api/projects" not in routes
    assert "/runtime-identity" not in routes
    for prefix in ("/ifplayer/host", "/Code/IFPlayer", "/host", "/code", "/codeoss", "/assets", "/rpg"):
        assert prefix + "/{tail}" not in routes
    assert "/{tail}" in routes
    handle = await start_local_listener(app, "127.0.0.1", 0)
    try:
        async with ClientSession() as client:
            url = f"http://127.0.0.1:{handle.port}/gallery"
            async with client.get(url) as response:
                assert response.status == 401
            async with client.get(url, headers={"X-CPH-Token": native_token}) as response:
                assert response.status == 200
                assert await response.json() == {"owner": "cards"}
            # Exercise the real multipart save handler, with EXIF packaging
            # doubled at its boundary. The incoming JPEG must reach that owner
            # unchanged, with its original top and bottom pixel positions.
            face = Image.new("RGB", (40, 60), "red")
            face.paste("blue", (0, 30, 40, 60))
            encoded = BytesIO()
            face.save(encoded, format="JPEG", quality=95, subsampling=0)
            jpeg = encoded.getvalue()
            CinterHTTP.cinterforge_parse_v1_card_uci = lambda value: {"date":"20261218", "type_code":"CRTL", "publisher":"ABC123", "identifier":"1"}
            CinterHTTP.cinterforgeCardSectionAndFolderForTemplate = lambda value: ("Control", "Silver")
            CinterHTTP.cinterforgeCardsPathForSave = lambda *args: Path.cwd() / "Cards"
            packaged = []
            def check_exif_input(path, metadata, artwork, source):
                assert Path(path).read_bytes() == jpeg, "save handler changed rendered JPEG bytes"
                with Image.open(path) as image:
                    assert image.getpixel((10, 10))[0] > 230
                    assert image.getpixel((10, 50))[2] > 230
                packaged.append(path)
            CinterHTTP.writeEXIF = check_exif_input
            form = FormData()
            form.add_field("uci", "ABC123CRTL20261218CINTER#1en")
            form.add_field("template_name", "AICTRL-Full-Silver")
            form.add_field("card", jpeg, filename="card.jpg", content_type="image/jpeg")
            async with client.post(f"http://127.0.0.1:{handle.port}/saveCard", data=form, headers={"X-CPH-Token":native_token}) as response:
                body = await response.text()
                assert response.status == 200, body
                assert packaged == [body] and Path(body).read_bytes() == jpeg
            # Same route, now with the portable CONV transcript payload. Keep
            # EXIF I/O doubled, but verify actual multipart metadata and image.
            import json, base64
            conv_uci = "ABC123CONV20261218CNTR#2en"
            conversation = {"uci":conv_uci,"card_type":"CONV","conversation":{"messages":[{"role":"user","text":"Hello"},{"role":"assistant","text":"Hi"}]}}
            CinterHTTP.cinterforge_parse_v1_card_uci = lambda value: {"date":"20261218", "type_code":"CONV", "publisher":"ABC123", "identifier":"CNTR"}
            CinterHTTP.cinterforgeCardSectionAndFolderForTemplate = lambda value: ("CONV", "CONV")
            def check_conv_exif(path, metadata, artwork, source):
                check_exif_input(path, metadata, artwork, source)
                form = json.loads(metadata)
                assert form['uci'] == conv_uci and form['card_section'] == 'CONV'
                extra = json.loads(form['__extra_json_blobs'])
                assets = next(item['data'] for item in extra if item['name']=='asset_list')
                asset = next(item for item in assets if item['role']=='conversation-json')
                assert json.loads(base64.b64decode(asset['dataUrl'].split(',',1)[1])) == conversation
            CinterHTTP.writeEXIF = check_conv_exif
            form = FormData()
            form.add_field('uci', conv_uci)
            form.add_field('template_name','CONV-CINTER')
            form.add_field('card_category','CONV')
            form.add_field('card',jpeg,filename='card.jpg',content_type='image/jpeg')
            form.add_field('asset_manifest',json.dumps([{'field':'card_asset_0','path':'conversation/'+conv_uci+'.card.json','role':'conversation-json','mime':'application/json'}]))
            form.add_field('card_asset_0',json.dumps(conversation).encode(),filename='conversation.json',content_type='application/json')
            async with client.post(f"http://127.0.0.1:{handle.port}/saveCard",data=form,headers={"X-CPH-Token":native_token}) as response:
                body=await response.text()
                assert response.status==200,body
                assert packaged[-1]==body and Path(body).read_bytes()==jpeg
    finally:
        await handle.stop()

asyncio.run(verify_native())
assert not any(name.startswith("cf.ifserver") for name in sys.modules)
try:
    CinterHTTP._make_app()
except RuntimeError as error:
    assert "native session credential" in str(error)
else:
    raise AssertionError("Desktop Card service accepted a non-native listener")

# Standalone keeps its existing authoring routes. Supply the separate owner
# as a fixture without running its developer migration or needing Stories.
sys.meta_path.remove(blocker)
os.environ.pop("CINTERFORGE_DESKTOP_APP_ROOT")
for name in ("cf.ifserver", "cf.ifserver.engine"):
    module = types.ModuleType(name)
    module.__path__ = []
    sys.modules[name] = module
embedded = types.ModuleType("cf.ifserver.engine.embedded_http")
embedded.handle = fixture_card_read
sys.modules[embedded.__name__] = embedded
standalone = CinterHTTP._make_app()
routes = {resource.canonical for resource in standalone.router.resources()}
assert "/ifplayer/api/projects" in routes
assert "/runtime-identity" in routes
assert "/ifplayer/host/{tail}" in routes
'''
    result = subprocess.run([sys.executable, '-I', '-B', '-c', script, str(application)],
                            cwd=storage, capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_card_catalog_rejects_legacy_template_payload(tmp_path):
    builds = tmp_path / 'Builds'
    generation = builds / 'Templates/Manifest/template_generation_report.json'
    generation.parent.mkdir(parents=True)
    generation.write_text(json.dumps({'templates': []}))
    packs = builds / 'Packs/Manifest/pack_dlc_manifest.json'
    packs.parent.mkdir(parents=True)
    packs.write_text(json.dumps({}))
    (packs.parent / 'plugins_distribution.json').write_text(json.dumps({
        'schema': 'cinterforge.plugins.distribution.v2', 'files': []}))
    with pytest.raises(RuntimeError, match='current native Card Templates'):
        STAGE.stage_card_catalog(builds, tmp_path / 'Catalog')
    assert not (tmp_path / 'Catalog').exists()


def native_pack_fixture(face, assets):
    """Native v3 payload block layout, including byte-exact nested Cards."""
    import struct
    blocks = [b'{}', json.dumps({'format': 'cinterforge.payload.assets', 'assets': [
        {'path': name, 'block': index + 2} for index, name in enumerate(assets)]}).encode(), *assets.values()]
    table_size = (len(blocks) + 1) * 8
    offsets = [28 + table_size]
    for block in blocks:
        offsets.append(offsets[-1] + len(block))
    marker = b'AI Control Data: '
    base = len(face) + len(marker) + 16
    return (face + marker + f'{base:016d}'.encode() + b'04200420'
            + struct.pack('<IIIII', 28, 3, 8, 8, table_size)
            + struct.pack('<' + 'Q' * len(offsets), *offsets) + b''.join(blocks))


def test_catalog_ownership_and_alias_projection(tmp_path):
    builds = tmp_path / 'Builds'
    catalog = tmp_path / 'Catalog'
    storage = tmp_path / 'User'
    contract = load_module('catalog_ownership', REPO.parent / 'CinterForgeServer/cf/io/CinterPluginCatalog.py')
    face = b'\xff\xd8\xfftemplate'
    alias = b'\xff\xd8\xffinstaller'
    pending = b'\xff\xd8\xffpending'
    payload = native_pack_fixture(b'\xff\xd8\xffpack', {'Templates/Example.jpg': face})
    records = []
    def record(relative, path, data):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        digest = hashlib.sha256(data).hexdigest()
        records.append({'path': relative, 'bytes': len(data), 'sha256': digest,
                        'key': f'CinterForgePlugins/Distribution/beta/Native/Objects/{digest}/{relative}'})
    generation = []
    for name, data in [('Example', face), ('INSTALL-App-Example', alias), ('Pending', pending)]:
        svg = builds / 'Templates/SVG' / (name + '.svg')
        svg.parent.mkdir(parents=True, exist_ok=True)
        svg.write_text('<svg/>')
        output = builds / 'Templates/Output' / (name + '.jpg')
        for prefix in ('Templates/', 'Catalog/Templates/'):
            record(prefix + name + '.jpg', output, data)
        generation.append({'template': name, 'output': str(output), 'status': 'generated'})
    gen = builds / 'Templates/Manifest/template_generation_report.json'
    gen.parent.mkdir(parents=True)
    gen.write_text(json.dumps({'payload_format': 'template-svg-rendered-v3', 'templates': generation}))
    owner = 'PACK-CORE-Example.jpg'
    duplicate = 'PACK-CORE-Other.jpg'
    for name in (owner, duplicate):
        for prefix in ('Packs/', 'Catalog/Packs/'):
            record(prefix + name, builds / 'Packs/Staged' / name, payload)
    listing = 'PACK-INSTALL-App-Example.jpg'
    record('Catalog/Packs/' + listing, builds / 'Intermediates/Packs/PackMasters' / listing, alias)
    manifest = builds / 'Packs/Manifest/pack_dlc_manifest.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'schema': 'cinterforge.pack_dlc_manifest.v1', 'packs': [
        {'content_id': Path(name).stem} for name in (owner, duplicate)]}))
    distribution = {'schema': contract.SCHEMA, 'channel': 'beta', 'family': 'Native', 'files': records,
                    'catalog': {'template_payload_format': 'template-svg-rendered-v3', 'collection': [
                        {'content_id': Path(listing).stem, 'pack_card_image': 'Catalog/Packs/' + listing,
                         'payload_kind': 'application', 'availability': 'coming_soon'}]}}
    (manifest.parent / 'plugins_distribution.json').write_text(json.dumps(distribution))
    policy = tmp_path / 'ownership.json'
    assignments = {'Example': {'owner': Path(owner).stem, 'kind': 'pack_member'},
                   'INSTALL-App-Example': {'owner': Path(listing).stem, 'kind': 'installer_listing'},
                   'Pending': {'owner': 'PACK-CORE-Not-Staged', 'kind': 'shared_core_pack'}}
    policy.write_text(json.dumps({'schema': 'cinterforge.template-ownership.v1', 'templates': assignments}))
    STAGE.stage_card_catalog(builds, catalog, ownership_path=policy)
    projected = json.loads((catalog / contract.MANIFEST_NAME).read_text())
    assert projected['pack_owned_templates'] == {'Example.jpg': [owner]}
    assert projected['catalog_template_aliases'] == {'INSTALL-App-Example.jpg': listing}
    assert set(projected['template_ownership_pending']) == {'Pending.jpg'}
    assert sorted(x.name for x in (catalog / 'Templates').glob('*.jpg')) == ['Pending.jpg']
    assert contract.catalog_template_aliases(projected, contract.distribution_records(projected)) == projected['catalog_template_aliases']
    def fetch(row, target):
        rel = row['path']
        if rel == 'Templates/INSTALL-App-Example.jpg':
            rel = 'Catalog/Packs/' + listing
        source = catalog / rel.removeprefix('Catalog/')
        target.write_bytes(source.read_bytes())
    def extract(card, folder):
        (folder / 'Example.jpg').write_bytes(face)
        return ['Example.jpg']
    # An old standalone copy is migrated to the installed owner's projection.
    old = storage / 'Catalog/Templates/Example.jpg'
    old.parent.mkdir(parents=True)
    old.write_bytes(face)
    contract.sync_catalog(storage, projected, fetch)
    result = contract.sync_installed(storage, projected, fetch, pack_metadata=lambda _: {'pack_title':'Example'},
                                     extract_templates=extract, install_all=True)
    assert not old.exists()
    assert (storage / 'PlugIns/Templates/Example.jpg').read_bytes() == face
    assert (storage / 'PlugIns/Templates/INSTALL-App-Example.jpg').read_bytes() == alias
    entries = {row['pack_dest']:row for row in result['entries']}
    assert entries[owner]['template_dests'] == ['Example.jpg']
    assert entries[duplicate]['template_dests'] == []
    installed = storage / 'PlugIns/Templates/Example.jpg'
    installed.write_bytes(b'corrupt')
    contract.sync_installed(storage, projected, fetch, pack_metadata=lambda _: {'pack_title':'Example'},
                            extract_templates=extract, install_all=True)
    assert installed.read_bytes() == face
    # Native startup is offline, verifies all sealed aliases, restores a lost
    # projection, and extracts Cinter's original built-in model from its Pack.
    conv_name = 'CONV-CINTER.jpg'
    weights = b'GGUF fixture bytes'
    asset = 'Models/Pleias-RAG-1b-Q4_K_M.gguf'
    conv = native_pack_fixture(b'\xff\xd8\xffconv', {asset: weights})
    # Add a built-in Card to the existing fixture using the real v3 layout.
    packed = native_pack_fixture(b'\xff\xd8\xffpack', {'Templates/Example.jpg': face,
                                                             'Templates/' + conv_name: conv})
    def replace_record(rel, data):
        digest = hashlib.sha256(data).hexdigest()
        row = next((x for x in projected['files'] if x['path'] == rel), None)
        value = dict(path=rel, sha256=digest, bytes=len(data),
                     key=f'CinterForgePlugins/Distribution/beta/Native/Objects/{digest}/{rel}')
        if row is None:
            projected['files'].append(value)
        else:
            row.update(value)
    for prefix in ('Packs/', 'Catalog/Packs/'):
        replace_record(prefix + owner, packed)
    (catalog / 'Packs' / owner).write_bytes(packed)
    for prefix in ('Templates/', 'Catalog/Templates/'):
        replace_record(prefix + conv_name, conv)
    projected['pack_owned_templates'][conv_name] = [owner]
    projected['catalog']['builtin_model'] = {'id': 'pleias-rag-1b-q4_k_m',
        'card': 'Templates/' + conv_name, 'asset': asset, 'bytes': len(weights),
        'sha256': hashlib.sha256(weights).hexdigest()}
    (catalog / contract.MANIFEST_NAME).write_text(json.dumps(projected))
    fresh = tmp_path / 'FreshUser'
    def launch():
        contract.runtime_sync(fresh, catalog, pack_metadata=lambda _: {'pack_title': 'Fixture'},
                              extract_templates=extract)
    launch()
    generated = fresh / 'PlugIns/Templates' / conv_name
    model = fresh / 'Models/BuiltIn/pleias-rag-1b-q4_k_m/Pleias-RAG-1b-Q4_K_M.gguf'
    assert generated.read_bytes() == conv and model.read_bytes() == weights
    assert not (fresh / 'Catalog/Templates' / conv_name).exists()
    assert (fresh / 'PlugIns/Templates/INSTALL-App-Example.jpg').read_bytes() == alias
    generated.unlink()
    model.write_bytes(b'bad model')
    launch()
    assert generated.read_bytes() == conv and model.read_bytes() == weights
    measured = [generated, model, fresh / 'PlugIns/Templates/INSTALL-App-Example.jpg']
    times = [p.stat().st_mtime_ns for p in measured]
    launch()
    assert times == [p.stat().st_mtime_ns for p in measured]
    bad = dict(projected, catalog_template_aliases={'INSTALL-App-Example.jpg': owner})
    with pytest.raises(RuntimeError, match='alias differs'):
        contract.catalog_template_aliases(bad, contract.distribution_records(bad))
    del assignments['Pending']
    policy.write_text(json.dumps({'schema': 'cinterforge.template-ownership.v1', 'templates': assignments}))
    with pytest.raises(RuntimeError, match='Assign a Template owner.*Pending'):
        STAGE.stage_card_catalog(builds, tmp_path / 'Invalid', ownership_path=policy)


def test_current_catalog_and_checkout_free_initialization(tmp_path, monkeypatch):
    """Exercise staged catalog discovery, real FileIO init and authenticated GET.

    Only the image/payload parser and dispatcher outside the initialization
    operation are substituted. This does not claim to launch full CinterEnv.
    """
    import shutil
    import sys

    builds = tmp_path / 'Builds'
    app_builds = tmp_path / 'App/Contents/Resources/Builds'
    application = app_builds / 'CardService/Application'
    catalog = application.parent / 'Catalog'
    storage = tmp_path / 'State'
    storage.mkdir()
    svg = builds / 'Templates/SVG/Assistant/Cards/CONV-CINTER.svg'
    svg.parent.mkdir(parents=True)
    svg.write_text('<svg/>')
    output = builds / 'Templates/Output/CONV-CINTER.jpg'
    output.parent.mkdir(parents=True)
    face = b'\xff\xd8\xfffixture card'
    import struct
    weights = b'GGUF test model'
    asset = 'Models/Pleias-RAG-1b-Q4_K_M.gguf'
    blocks = [b'{}', json.dumps({'format': 'cinterforge.payload.assets',
                              'assets': [{'path': asset, 'block': 2}]}).encode(), weights]
    table_size = (len(blocks) + 1) * 8
    offsets = [28 + table_size]
    for block in blocks:
        offsets.append(offsets[-1] + len(block))
    marker = b'AI Control Data: '
    offset = len(face) + len(marker) + 16
    output.write_bytes(face + marker + f'{offset:016d}'.encode() + b'04200420'
                       + struct.pack('<IIIII', 28, 3, 8, 8, table_size)
                       + struct.pack('<' + 'Q' * len(offsets), *offsets) + b''.join(blocks))
    installer = builds / 'Templates/Installers/CONV-CINTER.jpg'
    installer.parent.mkdir(parents=True)
    installer.write_bytes(face)
    (output.parent / 'CONV-RETIRED.jpg').write_bytes(face)
    report = builds / 'Templates/Manifest/template_generation_report.json'
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps({'payload_format': 'template-svg-rendered-v3',
        'templates': [{'template': 'CONV-CINTER',
        'output': str(output), 'status': 'generated'}]}))
    pack = builds / 'Intermediates/Packs/PackMasters/PACK-CINTER-Example.jpg'
    pack.parent.mkdir(parents=True)
    pack.write_bytes(face)
    staged = builds / 'Packs/Staged' / pack.name
    staged.parent.mkdir(parents=True)
    staged.write_bytes(face)
    manifest = builds / 'Packs/Manifest/pack_dlc_manifest.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'schema': 'cinterforge.pack_dlc_manifest.v1',
        'packs': [{'content_id': 'PACK-CINTER-Example'}]}))
    import hashlib
    records = []
    for relative, source in [('Packs/' + pack.name, pack), ('Catalog/Packs/' + pack.name, pack),
                             ('Templates/' + output.name, output), ('Catalog/Templates/' + output.name, output)]:
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        records.append({'path': relative, 'bytes': len(data), 'sha256': digest,
                        'key': f'CinterForgePlugins/Distribution/beta/Native/Objects/{digest}/{relative}'})
    (manifest.parent / 'plugins_distribution.json').write_text(json.dumps({
        'schema': 'cinterforge.plugins.distribution.v2', 'channel': 'beta', 'family': 'Native', 'files': records,
        'catalog': {'template_payload_format': 'template-svg-rendered-v3',
                    'builtin_model': {'id': 'pleias-rag-1b-q4_k_m', 'card': 'Templates/CONV-CINTER.jpg',
                                      'asset': asset, 'bytes': len(weights), 'sha256': hashlib.sha256(weights).hexdigest()}}}))
    STAGE.stage_card_catalog(builds, catalog)
    assert sorted(path.name for path in (catalog / 'Templates').iterdir()) == ['CONV-CINTER.jpg']
    assert (catalog / 'Packs' / pack.name).read_bytes() == face
    site = app_builds / DESKTOP.SITE
    mode = site / 'Code/Workspaces/app_mode.json'
    mode.parent.mkdir(parents=True)
    shutil.copy2(WEBAPP / 'static/Code/Workspaces/app_mode.json', mode)
    (site / 'index.html').write_text('<html></html>')
    io_root = application / 'cf/io'
    io_root.mkdir(parents=True)
    server = REPO.parent / 'CinterForgeServer/cf/io'
    for name in ('CinterHTTP.py', 'CinterLocalHTTP.py', 'CinterLog.py', 'CinterIO.py',
                 'CinterFileIO.py', 'CinterSession.py', 'CinterSteam.py', 'CinterPluginCatalog.py', 'CinterPluginScripts.py'):
        shutil.copy2(server / name, io_root / name)
    plugin_root = application / 'PluginCode'
    plugin_root.mkdir()
    shutil.copy2(REPO.parent / 'CinterForgePlugins/Assistants/Creative Suite/PluginCode/EXPERIENCE-TCG.js',
                 plugin_root / 'EXPERIENCE-TCG.js')
    monkeypatch.setenv('CINTERFORGE_DESKTOP_APP_ROOT', str(app_builds))
    monkeypatch.setenv('CINTERFORGE_DESKTOP_SITE_ROOT', str(site))
    monkeypatch.setenv('CINTERFORGE_DESKTOP_CATALOG_ROOT', str(catalog))
    monkeypatch.setenv('CINTERFORGE_DESKTOP_USER_DATA_ROOT', str(storage))
    monkeypatch.setenv('CINTERFORGE_INSTALL_STORAGE_ROOT', str(storage))
    monkeypatch.setenv('CINTERFORGE_BUILD_MODE', 'Release')
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'installed')
    monkeypatch.delenv('CINTERFORGE_IF_TOOLCHAIN_ROOT', raising=False)
    script = '''
import asyncio
import sys
import os
import secrets
import types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
uci = types.ModuleType("cf.io.CinterUCI")
uci.UCI = object
uci.writeEXIF = lambda *args: None
uci.get_embedded_asset_from_card = lambda *args: None
uci.get_cached_embedded_json_blobs = lambda path: {
    "template_json": {"template_name": Path(path).stem},
    "card_json": {"schema": "cinterforge.pack.payload.v1"} if Path(path).stem.startswith("PACK-") else {}}
sys.modules[uci.__name__] = uci
from cf.io import CinterFileIO as files, CinterHTTP as http
from cf.io.CinterLocalHTTP import start_local_listener
from aiohttp import ClientSession

def forbidden(*args, **kwargs):
    raise AssertionError("Native initialization must not use Steam, source discovery, or preallocate a Card UCI")
files.get_current_steam_id = forbidden
files._cinterforgeSourceCheckoutRootPath = forbidden
files.peek_next_control_card_uci = forbidden
files.save_cinter = forbidden

async def dispatch(cinter):
    if cinter.commandString.startswith("chat?"):
        raise ValueError("Text model did not return usable artwork text")
    if cinter.commandString.startswith("title?"):
        raise RuntimeError("Model initialization failed")
    await files.initializeServer(cinter)

http.gCinter = types.SimpleNamespace(HandleCinterCommand=dispatch, steam_id_hashed="OLD123")
token = secrets.token_urlsafe(36)

async def verify():
    handle = await start_local_listener(http._make_app(token), "127.0.0.1", 0)
    try:
        async with ClientSession() as client:
            script_url = f"http://127.0.0.1:{handle.port}/cinter/plugin-script?template=EXPERIENCE-TCG-Food"
            async with client.get(script_url) as response:
                assert response.status == 401
            async with client.get(script_url, headers={"X-CPH-Token": token}) as response:
                assert response.status == 200, await response.text()
                assert response.content_type == "text/javascript"
                assert await response.read() == (Path(sys.argv[1]) / "PluginCode/EXPERIENCE-TCG.js").read_bytes()
            async with client.get(script_url.replace("EXPERIENCE-TCG-Food", "Missing"), headers={"X-CPH-Token": token}) as response:
                assert response.status == 404
            for path, status, error in [("/chat?llm_output_kind=prompt&prompt=Cyber+Ruins", 422, "Text model did not return usable artwork text"),
                                        ("/title?prompt=Cyber+Ruins", 500, "Model initialization failed")]:
                helper_url = f"http://127.0.0.1:{handle.port}" + path
                async with client.get(helper_url) as response:
                    assert response.status == 401
                async with client.get(helper_url, headers={"X-CPH-Token": token}) as response:
                    assert response.status == status, await response.text()
                    assert error in (await response.json())["error"]
            url = f"http://127.0.0.1:{handle.port}/Code/Workspaces/app_mode.json?mode=Desktop"
            async with client.get(url) as response:
                assert response.status == 401
            async with client.get(url, headers={"X-CPH-Token": token}) as response:
                result = await response.json()
                assert response.status == 200, result
                assert result["app_mode"] == "Desktop" and result["default_workspace"] == "Terminal"
                assert result["entitlements"] == [] and result["account_authenticated"] is False
                assert result["entitlement_policy"] == "account"
                assert result["account_mode"] is True and result["workspace_access"] == "Account"
                assert result["steam_id_hashed"] == "" and result["next_control_card_uci"] == ""
                local_id = result["cinterforge_id"]
                assert len(local_id) == 6 and local_id[0].isalpha()
                assert result["active_publisher_code"] == local_id
                assert result["collection_owner_folder"] == f"Local ({local_id})"
                assert files.cinterforge_generated_publisher_from_cinter(http.gCinter) == local_id
                assert files.cinterforge_generated_publisher_storage_folder_from_cinter(None, local_id) == f"Local ({local_id})"
                assert Path(files.cinterforgeCardStoragePathForUCI(f"{local_id}CONV20261218CINTER#1en")) == Path(os.environ["CINTERFORGE_DESKTOP_USER_DATA_ROOT"]) / "Cards" / f"Local ({local_id})" / "CONV" / "20261218"
                assert [entry["name"] for entry in result["templates"]] == ["CONV-CINTER"]
            os.environ["CINTERFORGE_BUILD_MODE"] = "Debug"
            async with client.get(url, headers={"X-CPH-Token": token}) as response:
                result = await response.json()
                assert response.status == 200, result
                assert result["entitlement_policy"] == "developer"
                assert result["workspace_access"] == "Account" and result["account_mode"] is True
                assert result["cinterforge_id"] == local_id
            os.environ["CINTERFORGE_BUILD_MODE"] = "Release"
            storage = Path(os.environ["CINTERFORGE_INSTALL_STORAGE_ROOT"])
            assert (storage / "PlugIns/Templates/CONV-CINTER.jpg").is_file()
            assert (storage / "PlugIns/Packs/PACK-CINTER-Example.jpg").is_file()
            assert (storage / "Catalog/Packs/PACK-CINTER-Example.jpg").is_file()
            assert (storage / "PlugIns/Templates/CONV-CINTER.jpg").read_bytes().endswith(b"GGUF test model")
            assert (storage / "Models/BuiltIn/pleias-rag-1b-q4_k_m/Pleias-RAG-1b-Q4_K_M.gguf").read_bytes() == b"GGUF test model"
            assert not (storage / "ServerSettings.json").exists()
            # A second independent launch repairs missing/corrupt managed bytes
            # from the sealed local source, even if the installed receipt is lost.
            import urllib.request
            urllib.request.urlopen = forbidden
            user_data = storage / "Cards/personal.jpg"
            user_data.parent.mkdir(parents=True, exist_ok=True)
            user_data.write_bytes(b"personal Card")
            template = storage / "PlugIns/Templates/CONV-CINTER.jpg"
            pack = storage / "PlugIns/Packs/PACK-CINTER-Example.jpg"
            model = storage / "Models/BuiltIn/pleias-rag-1b-q4_k_m/Pleias-RAG-1b-Q4_K_M.gguf"
            catalog_template = storage / "Catalog/Templates/CONV-CINTER.jpg"
            template.unlink()
            pack.write_bytes(b"corrupt")
            model.write_bytes(b"corrupt")
            catalog_template.unlink()
            (storage / "PlugIns/cinterforge_installed_plugins.json").write_text("broken json")
            files.cinterforgeSyncPluginTemplatesFromInstalledDLCModels(force=True)
            assert template.read_bytes().endswith(b"GGUF test model")
            assert catalog_template.read_bytes() == template.read_bytes()
            assert pack.read_bytes() == (Path(os.environ["CINTERFORGE_DESKTOP_CATALOG_ROOT"]) / "Packs/PACK-CINTER-Example.jpg").read_bytes()
            assert model.read_bytes() == b"GGUF test model"
            assert user_data.read_bytes() == b"personal Card"
            times = [path.stat().st_mtime_ns for path in (template, pack, model, catalog_template)]
            files.cinterforgeSyncPluginTemplatesFromInstalledDLCModels(force=True)
            assert times == [path.stat().st_mtime_ns for path in (template, pack, model, catalog_template)]
            # An actual initialization failure must retain its message, not
            # become aiohttp's anonymous 500 page.
            def broken(*args):
                raise RuntimeError("fixture initialization failure")
            files.cinterforgeTemplatesPath = broken
            async with client.get(url, headers={"X-CPH-Token": token}) as response:
                assert response.status == 500
                assert (await response.json())["error"] == "RuntimeError: fixture initialization failure"
    finally:
        await handle.stop()

asyncio.run(verify())
'''
    result = subprocess.run([sys.executable, '-I', '-B', '-c', script, str(application)],
                            cwd=storage, capture_output=True, text=True, timeout=20)
    assert result.returncode == 0, result.stdout + result.stderr
    assert 'fixture initialization failure' in result.stdout


@pytest.mark.parametrize('system,env_name,suffix', [
    ('Darwin', None, 'Library/Application Support/CinterForge'),
    ('Linux', 'XDG_DATA_HOME', 'xdg/CinterForge'),
    ('Windows', 'LOCALAPPDATA', 'local/CinterForge'),
])
def test_native_application_root_contract(tmp_path, monkeypatch, system, env_name, suffix):
    from types import SimpleNamespace
    paths = load_module('native_paths', REPO / 'webapp/runtime/CinterForgePaths.py')
    monkeypatch.delenv('CINTERFORGE_ROOT', raising=False)
    monkeypatch.setattr(paths.platform, 'system', lambda: system)
    monkeypatch.setattr(paths.Path, 'home', lambda: tmp_path)
    if system != 'Windows':
        import pwd
        monkeypatch.setattr(pwd, 'getpwuid', lambda uid: SimpleNamespace(pw_dir=str(tmp_path)))
    if env_name:
        monkeypatch.setenv(env_name, str(tmp_path / suffix.split('/')[0]))
    assert paths.application_root() == tmp_path / suffix
    assert paths.application_root(create=True).is_dir()
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'custom'))
    assert paths.application_root() == tmp_path / 'custom'
    with pytest.raises(ValueError, match='Steam'):
        paths.application_root(tmp_path / 'steamapps' / 'CinterForge')


def test_installed_terminal_uses_one_writable_root(tmp_path, monkeypatch):
    """Stage, HTTP, trusted shell, Code and CraftMaster share the native root."""
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeSessions as sessions
    from runtime import CinterForgeSettings as settings
    from runtime import CinterForgeAuthentication as auth
    from runtime import CinterForgeDevTools as devtools
    from runtime.CinterForgeCode import CinterForgeCodeWorkspace
    from host.lifecycle.CinterForgeNativeOwner import existing_native_owner

    native = tmp_path / 'CinterForge'
    packaged = native / 'Applications/macOS/CinterForge Terminal/2026/CinterForge Terminal.app/Contents/Resources/Builds'
    packaged.mkdir(parents=True)
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'installed')
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(tmp_path / 'Builds'))
    monkeypatch.setenv('CINTER_USER_HOME', str(tmp_path))
    monkeypatch.setattr(settings, 'ASSETS', packaged / 'Python/Host')
    monkeypatch.setattr(sessions, '_real_login_home', lambda: tmp_path)
    root = sessions._terminal_mutable_root(packaged)
    assert root == native
    assert sessions._runtime_logs_root(root) == native / 'Logs/CinterForgeTerminal/Runtime'
    env = sessions._session_environment(root, 'mac')
    assert env['CINTER_TERMINAL_WRITABLE_ROOT'] == str(native)
    assert env['CINTERFORGE_ROOT'] == str(native)
    assert 'CINTER_BUILDS_ROOT' not in env
    assert env['TMPDIR'] == str(native / 'Intermediates/CinterForgeTerminal/Sessions/mac/tmp')
    assert auth._lan_login_path(root) == native / 'Settings/Terminal/lan-login.json'
    assert auth._lan_owner_path(root) == native / 'Settings/Terminal/http-owner.json'
    assert existing_native_owner(native) is None
    assert devtools._devtools_builds_pin() == native / 'Settings/Terminal/devtools-builds.json'
    assert devtools._server_environment_root(root, 'mac') == native / 'Applications/Runtime/mac/arm64/RuntimeEnv'
    from runtime.CinterForgePaths import projects_root
    from runtime.CinterForgeState import _if_project_dirs
    (native / 'Projects' / 'STORY-Example').mkdir(parents=True)
    assert projects_root() == native / 'Projects'
    assert _if_project_dirs(native) == [native / 'Projects']
    workspace = CinterForgeCodeWorkspace(root, system='mac')
    assert workspace.state_file == native / 'Settings/Terminal/workspace.json'
    assert not (native / 'TerminalState').exists()
    assert not (tmp_path / 'Builds').exists()
    assert not list(packaged.iterdir())
    monkeypatch.setenv('CINTERFORGE_ROOT', str(packaged / 'unwanted'))
    with pytest.raises(RuntimeError, match='outside packaged resources'):
        sessions._terminal_mutable_root(packaged)
    assert not (packaged / 'unwanted').exists()


def test_runtimeenv_stage_uses_native_runtime_directory(tmp_path, monkeypatch):
    """Verify the actual Stage destination and IF storage argument, without a download."""
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeDevTools as devtools

    builds = tmp_path / 'Builds'
    native = tmp_path / 'CinterForge'
    source = devtools._server_environment_root(builds, 'mac')
    assert source == builds / 'Applications/CinterForgeServer/Installed/mac/arm64/RuntimeEnv'
    source.mkdir(parents=True)
    (source / 'fixture').write_text('verified source')
    artifact = {'platform': 'mac', 'arch': 'arm64', 'version': '0.1.0', 'sha256': 'a' * 64, 'bytes': 15}
    receipt = {'artifact': artifact}
    monkeypatch.setattr(devtools, '_server_environment_receipt', lambda root: receipt)
    monkeypatch.setattr(devtools, '_verify_server_environment', lambda root, record: True)
    monkeypatch.setattr(devtools, '_cached_runtime_candidate', lambda root, target: (None, artifact))
    monkeypatch.setattr(devtools, '_server_environment_current', lambda root, record: False)
    recorded = []
    monkeypatch.setattr(devtools, '_runtime_if_resources', lambda *args: recorded.append(args))
    def promote(candidate, root, record):
        assert record == receipt
        candidate.rename(root)
    monkeypatch.setattr(devtools, '_replace_server_environment', promote)
    staged = devtools.stage_runtime_environment(builds, native, 'mac')
    assert staged == native / 'Applications/Runtime/mac/arm64/RuntimeEnv'
    assert (staged / 'fixture').read_text() == 'verified source'
    assert recorded == [(staged, native, 'stage', builds)]
    assert not (native / 'TerminalState').exists()
    assert (source / 'fixture').is_file()

    # Setup delegates a stale local dependency once; ordinary native Full
    # development materialization never invokes the acceptance producer.
    (tmp_path / 'CinterForgeServer').mkdir()
    monkeypatch.delenv('CINTERFORGE_LOCAL_DEV', raising=False)
    repairs = []
    def cached(*args):
        if not repairs:
            raise RuntimeError('Local Server RuntimeEnv Build/Stage/Test mismatch')
        return source, artifact
    monkeypatch.setattr(devtools, '_cached_runtime_candidate', cached)
    monkeypatch.setattr(devtools, 'prepare_local_runtimeenv', lambda *args: repairs.append(args))
    monkeypatch.setattr(devtools, '_server_environment_current', lambda *args: True)
    devtools.prepare_runtime_environment(builds, 'mac')
    assert repairs == [(builds, 'mac')]
    repairs.clear()
    monkeypatch.setenv('CINTERFORGE_LOCAL_DEV', '1')
    with pytest.raises(RuntimeError, match='Build/Stage/Test mismatch'):
        devtools.prepare_runtime_environment(builds, 'mac')
    assert not repairs


def test_bedrock_consent_shared_by_setup_and_staged_desktop(tmp_path, monkeypatch):
    """Use the actual owner Stage mapping and desktop manager, with isolated native state."""
    import os
    import shutil
    import sys

    monkeypatch.syspath_prepend(str(REPO))
    from host.lifecycle.craftmaster_dependency import craftmaster_minecraft_files
    from host.lifecycle.universal_package import _terminal_resource_members

    tmp_path = tmp_path.resolve()
    owner = REPO.parent / 'cinterforge-craftmaster'
    sdk = REPO.parent / 'CinterForgeServer/ServerSDK/Bedrock'
    stage = tmp_path / 'Stage'
    sources = {
        'data/CinterForgeBedrockAccess.py': sdk / 'CinterForgeBedrockAccess.py',
        'data/CinterForgeBedrockProperties.py': owner / 'data/CinterForgeBedrockProperties.py',
        'data/lifecycle/application_paths.py': owner / 'lifecycle/application_paths.py',
    }
    for pack in ('bedrock_status_bridge', 'bedrock_terminal_resources', 'bedrock_testgrounds'):
        sources['data/' + pack + '/manifest.json'] = sdk / 'Packs' / pack / 'manifest.json'
    manifest = {}
    for name, source in sources.items():
        member = stage / name
        member.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, member)
        manifest[name] = hashlib.sha256(member.read_bytes()).hexdigest()
    (stage / 'manifest.json').write_text(json.dumps({'files': manifest}))
    mapped = craftmaster_minecraft_files(stage / 'data')
    consent = 'runtime/CinterForgeBedrockConsent.py'
    assert consent in _terminal_resource_members()
    assert mapped[consent] == stage / 'data/lifecycle/application_paths.py'
    webapp = tmp_path / 'Installed/webapp'
    shutil.copytree(REPO / 'webapp/runtime', webapp / 'runtime',
                    ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
    for name, source in mapped.items():
        destination = webapp / name
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, destination)
    # Exercise CLI migration from an old installed CraftMaster receipt, followed
    # by a real staged Terminal manager and the reverse WebView-to-CLI path.
    script = """
import json
import os
from pathlib import Path
import sys
owner, webapp, native, builds = map(Path, sys.argv[1:])
sys.path[:0] = [str(owner), str(webapp)]
from data import CinterForgeLifecycleBedrock as cm
from runtime.CinterForgeBedrock import CinterForgeBedrockManager
legacy = native / 'Servers/Bedrock/Run/CinterForgeCraftMaster/eula-acceptance.json'
legacy.parent.mkdir(parents=True)
record = {'schema': 'cinterforge.bedrock.acceptance.v1', 'accepted': True,
          'eula': cm.EULA_URL, 'privacy': cm.PRIVACY_URL, 'timestamp_utc': 1700000000,
          'application': 'CinterForgeCraftMaster'}
legacy.write_text(json.dumps(record))
cm.require_bedrock_eula(builds, 'linux', app='CinterForgeTerminal', interactive=False)
manager = CinterForgeBedrockManager(builds, 'linux', user_install=True)
assert manager.accepted()
assert json.loads(manager.receipt.read_text()) == record
assert manager.receipt == native / 'Settings/Licenses/Bedrock.json'
assert not (manager.run_root / 'eula-acceptance.json').exists()
# A separately configured local installation has no consent until its own UI accepts.
other = native.parent / 'Other'
os.environ['CINTERFORGE_ROOT'] = str(other)
manager = CinterForgeBedrockManager(builds, 'linux', user_install=True)
assert not manager.accepted()
assert manager.accept(True) == {'eula_accepted': True}
cm.require_bedrock_eula(builds, 'linux', app='CinterForgeCraftMaster', interactive=False)
assert manager.receipt == other / 'Settings/Licenses/Bedrock.json'
"""
    builds = tmp_path / 'Builds'
    builds.mkdir()
    native = tmp_path / 'CinterForge'
    env = dict(os.environ, CINTERFORGE_ROOT=str(native), CPH_APP_ID='CinterForgeTerminal')
    subprocess.run([sys.executable, '-B', '-c', script, str(owner), str(webapp),
                    str(native), str(builds)], cwd=tmp_path, env=env, check=True)
    # Never stage a tampered or outdated shared owner policy.
    mapped[consent].write_text('class BedrockConsent: pass\n')
    with pytest.raises(RuntimeError, match='checksum mismatch'):
        craftmaster_minecraft_files(stage / 'data')
    mapped[consent].write_text('def application_root(): pass\n')
    manifest['data/lifecycle/application_paths.py'] = hashlib.sha256(mapped[consent].read_bytes()).hexdigest()
    (stage / 'manifest.json').write_text(json.dumps({'files': manifest}))
    with pytest.raises(RuntimeError, match='obsolete Bedrock consent policy'):
        craftmaster_minecraft_files(stage / 'data')


def test_managed_vm_and_toolchains_use_application_root(tmp_path, monkeypatch):
    import sys
    monkeypatch.syspath_prepend(str(REPO))
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from host.mac import mac_bootstrap
    from host.linux import managed_backend
    from host.lifecycle.CinterForgeLifecycleVM import CinterForgeLifecycleVM
    from runtime.CinterForgeVM import CinterForgeVM
    from host.windows.windows_environment import WindowsCrossEnvironment
    from runtime import CinterForgeSessions as sessions

    # Use a physically short isolated fixture for Lima's Unix socket limit.
    import tempfile
    with tempfile.TemporaryDirectory(prefix='cf-path-') as directory:
        native = Path(directory) / 'CinterForge'
        native.mkdir()
        monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
        builds = tmp_path / 'Builds'
        builds.mkdir()
        source = builds / 'Applications/CreativeSuite/Built/cinterforge-os/linux/Source'
        assert managed_backend.storage_root(source) == native / 'CFTVM/U'
        assert mac_bootstrap.managed_state_root(builds) == native / 'CFTVM/U'
        vm = CinterForgeLifecycleVM(builds)
        assert vm.state_root() == native / 'CFTVM/T'
        env = vm.environment(native / 'Toolchains')
        assert env['CINTERFORGE_ROOT'] == str(native)
        profile = native / 'CFTVM/T/c/t/colima.yaml'
        profile.parent.mkdir(parents=True)
        profile.write_text('fixture')
        (native / 'CFTVM/T/l/colima-t').mkdir(parents=True)
        runtime = CinterForgeVM('t', real_login_home=tmp_path)
        assert runtime.state_root() == vm.state_root()
        assert sessions._runtime_logs_root(builds) == native / 'Logs/CinterForgeTerminal/Runtime'
        cross = WindowsCrossEnvironment(builds)
        cross.provider = 'docker-linux-amd64-wine'
        assert cross.path(native / 'Toolchains/Windows/MSYS2') == '/run/cinterforge/Toolchains/Windows/MSYS2'
        assert not (builds / 'CFTVM').exists()
        assert not (builds / 'Toolchains').exists()
        assert not (builds / 'Logs').exists()



def test_mac_pkg_config_wrapper_with_spaces(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO))
    from host.mac.mac_bootstrap import _quote_pkg_config_wrapper

    prefix = tmp_path / 'Application Support/CinterForge/Toolchains/mac/env'
    binary_dir = prefix / 'bin'
    binary_dir.mkdir(parents=True)
    backend = binary_dir / 'pkg-config.bin'
    backend.write_text('#!/bin/bash\nprintf "%s\\n" "$@"\n')
    backend.chmod(0o755)
    wrapper = binary_dir / 'pkg-config'
    wrapper.write_text('''#!/bin/bash
_guess_prefix() {
    local _GUESS_FILE="${BASH_SOURCE[0]}"
    echo $(dirname $(dirname ${_GUESS_FILE}))
}
PC_PREFIX=$(_guess_prefix)
PC_PATH_BUILD="$(${PC_PREFIX}/bin/pkg-config.bin --variable pc_path pkg-config)"
[[ "$PC_PATH_BUILD" == $'--variable\npc_path\npkg-config' ]] || exit 1
${PC_PREFIX}/bin/pkg-config.bin --define-prefix "$@"
''')
    wrapper.chmod(0o755)
    # A package cache hard link must not be changed by Setup.
    cached = tmp_path / 'cached-pkg-config'
    cached.hardlink_to(wrapper)
    original = cached.read_bytes()
    _quote_pkg_config_wrapper(prefix)
    repaired = wrapper.read_bytes()
    assert repaired != original
    assert cached.read_bytes() == original
    assert subprocess.check_output([str(wrapper), '--modversion', 'cairo'], text=True).splitlines() == [
        '--define-prefix', '--modversion', 'cairo']
    assert subprocess.check_output([str(wrapper), '--version'], text=True).splitlines() == [
        '--define-prefix', '--version']
    _quote_pkg_config_wrapper(prefix)
    assert wrapper.read_bytes() == repaired
    assert sorted(p.name for p in binary_dir.iterdir()) == ['pkg-config', 'pkg-config.bin']


@pytest.mark.parametrize('override, explicit, suffix', [
    (None, None, '/beta'),
    ('public', None, ''),
    ('public', 'beta', '/beta'),
])
def test_devtools_manifest_channel(monkeypatch, override, explicit, suffix):
    import urllib.request
    from urllib.error import HTTPError
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeDevTools import _public_manifest

    public = 'https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution'
    channels = {'public': public, 'beta': public + '/beta'}
    monkeypatch.delenv('CINTER_DEVTOOLS_DISTRIBUTION', raising=False)
    if override:
        monkeypatch.setenv('CINTER_DEVTOOLS_DISTRIBUTION', channels[override])
    calls = []

    def missing(request, **kwargs):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 404, 'Not Found', {}, None)

    monkeypatch.setattr(urllib.request, 'urlopen', missing)
    with pytest.raises(RuntimeError, match='HTTP Error 404: Not Found'):
        _public_manifest('2026', distribution=channels.get(explicit), component='win')
    assert calls == [public + suffix + '/devtools-win-artifacts.json']


def test_devtools_manifest_missing_fails_once(monkeypatch):
    from urllib.error import HTTPError
    import urllib.request
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeDevTools import _public_manifest

    calls = []

    def missing(request, **kwargs):
        calls.append(request.full_url)
        raise HTTPError(request.full_url, 404, 'Not Found', {}, None)

    monkeypatch.setattr(urllib.request, 'urlopen', missing)
    url = 'https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta'
    with pytest.raises(RuntimeError, match='HTTP Error 404: Not Found'):
        _public_manifest('2026', distribution=url)
    assert calls == [url + '/devtools-mac-artifacts.json']


@pytest.mark.parametrize('scenario, installs, probes, error', [
    ('present', 0, 1, None),
    ('missing', 1, 2, None),
    ('broken', 0, 1, 'rsync version failed'),
    ('ssh-failed', 0, 1, 'SSH connection refused'),
    ('invalid-response', 0, 1, 'unexpected response'),
    ('still-missing', 1, 2, 'still missing'),
    ('install-failed', 1, 1, 'apt failed'),
])
def test_setup_guest_rsync_colima_status_contract(
        tmp_path, monkeypatch, scenario, installs, probes, error):
    monkeypatch.syspath_prepend(str(REPO))
    from host.lifecycle import amd64_backend, setup_dirty

    guest_bin = tmp_path / 'guest-bin'
    guest_bin.mkdir()
    rsync = guest_bin / 'rsync'
    environment = {'PATH': str(guest_bin)}
    actual_run = subprocess.run
    commands = []
    installation = []
    receipts = []
    sdk = tmp_path / 'Application Support/CinterForge/Toolchains'
    ssh = [str(sdk / 'mac/env/bin/colima'), 'ssh', '--profile', 't', '--']

    def write_rsync(broken=False):
        rsync.write_text('#!/bin/sh\n' + (
            'echo "rsync version failed" >&2\nexit 3\n' if broken else
            'test "$1" = --version\n'))
        rsync.chmod(0o755)

    if scenario in ('present', 'broken'):
        write_rsync(broken=scenario == 'broken')

    def guest_probe(argv, **kwargs):
        commands.append(argv)
        assert argv[:len(ssh)] == ssh
        assert argv[len(ssh):len(ssh) + 2] == ['sh', '-c']
        assert kwargs['env'] == environment
        if scenario == 'ssh-failed':
            return subprocess.CompletedProcess(argv, 1, '', 'SSH connection refused')
        if scenario == 'invalid-response':
            return subprocess.CompletedProcess(argv, 0, 'unexpected response', '')
        # Execute the actual probe with an isolated guest PATH. Simulate the
        # observed Colima behavior: nonzero remote statuses become exit 1.
        result = actual_run(['/bin/sh', '-c', argv[-1]], **kwargs)
        if result.returncode:
            result.stderr += f'Colima: exit status {result.returncode}'
            result.returncode = 1
        return result

    def install(argv, env, **kwargs):
        assert argv[:len(ssh)] == ssh
        assert argv[len(ssh):len(ssh) + 3] == ['sudo', 'sh', '-c']
        assert 'apt-get install -y --no-install-recommends rsync' in argv[-1]
        assert env == environment
        installation.append(argv)
        if scenario == 'install-failed':
            raise RuntimeError('apt failed')
        if scenario != 'still-missing':
            write_rsync()

    monkeypatch.setattr(amd64_backend.subprocess, 'run', guest_probe)
    monkeypatch.setattr(setup_dirty, 'record_verified_t_guest', receipts.append)
    vm = SimpleNamespace(profile='t', progress=lambda message: None, run_checked=install)
    builds = tmp_path / 'Builds'
    if error:
        with pytest.raises(RuntimeError, match=error):
            amd64_backend._setup_guest_rsync(builds, vm, sdk, environment)
        assert receipts == []
    else:
        amd64_backend._setup_guest_rsync(builds, vm, sdk, environment)
        assert receipts == [builds]
    assert len(installation) == installs
    assert len(commands) == probes


@pytest.fixture
def sealed_devtools(tmp_path, monkeypatch):
    from host.lifecycle import unpacked_release as lifecycle
    from webapp.runtime.CinterForgePaths import DEVTOOLS_COMPONENTS, devtools_component
    from host.lifecycle import universal_package as up

    builds = tmp_path / 'Builds'
    builds.mkdir()
    native = tmp_path / 'CinterForge'
    monkeypatch.setattr(lifecycle, 'application_root', lambda: native)
    members = ('mac/env/bin/ffmpeg', 'mac/env/bin/docker', 'mac/mamba/bin/micromamba',
               'mac/lima/bin/limactl', 'mac/qemu/bin/qemu-img', 'mac/linuxkit/bin/linuxkit',
               'Windows/MSYS2/ucrt64/bin/ffmpeg.exe', 'WebView2/sdk.dll', 'WindowsMSI/wix',
               'WindowsCross/active-image.json', 'WindowsCross/image.tar',
               'Linux/hfsutils/package.deb', 'Retro68/retro68-amd64.tar',
               'WebView/source/webview.h', 'Python/Host/python', 'PowerShell/pwsh',
               'TargetRunners/runner')
    entries = {}
    for member in members:
        path = native / 'Toolchains' / member
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(member.encode())
        path.chmod(0o755)
        name = 'DevTools/Builds/Toolchains/' + member
        entries[name] = {'source': str(path), 'sha256': lifecycle._sha(path),
                         'bytes': path.stat().st_size, 'mode': 0o755,
                         'stat': lifecycle._stat(path)}
    readme = builds / 'README.txt'
    readme.write_text('Test SDK')
    entries['DevTools/README.txt'] = {'source': str(readme), 'sha256': lifecycle._sha(readme),
                                    'bytes': readme.stat().st_size, 'mode': 0o644,
                                    'stat': lifecycle._stat(readme)}
    fingerprint = lifecycle._fingerprint({name: [item['sha256'], item['mode']]
                                         for name, item in entries.items()})
    lifecycle._atomic_json(lifecycle._built_receipt(builds, up.HOST_RELEASE, devtools=True),
                           {'schema': lifecycle.BUILT_SCHEMA, 'release': up.HOST_RELEASE,
                            'targets': {'devtools': {'files': entries, 'fingerprint': fingerprint}}})
    lifecycle.devtools_stage(builds)
    lifecycle.devtools_stage(builds, tested=True)
    return builds, native, entries


@pytest.mark.parametrize('status', [206, 200])
@pytest.mark.parametrize('label, prefix, length_matches, passes', [
    ('mac', b'\x00', True, True),
    ('CinterForgeTerminal-mac.dmg', b'\x00', True, True),
    ('CinterForgeTerminal-mac.dmg', b'', True, False),
    ('CinterForgeTerminal-mac.dmg', b'\x00', False, False),
    ('linux', b'P', True, True),
    ('CinterForgeTerminal-linux.zip', b'P', True, True),
    ('CinterForgeTerminal-linux.zip', b'\x00', True, False),
])
def test_public_release_artifact_format(status, label, prefix, length_matches, passes, monkeypatch):
    """Both full and scoped Publish use the same unsigned CDN GET verifier."""
    import urllib.request
    from host.lifecycle import universal_package as up

    size = 2719864887
    actual = size if length_matches else size + 1
    requests = []

    class Response(io.BytesIO):
        def getcode(self):
            return self.status

    def open_public(request, *, timeout):
        requests.append(request)
        response = Response(prefix)
        response.status = status
        response.headers = ({'Content-Range': f'bytes 0-0/{actual}'} if status == 206
                            else {'Content-Length': str(actual)})
        return response

    monkeypatch.setattr(urllib.request, 'urlopen', open_public)
    url = 'https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta/' + label
    if passes:
        up._public_http_attempt(label, url, size)
    else:
        with pytest.raises(RuntimeError, match='Public artifact'):
            up._public_http_attempt(label, url, size)
    assert len(requests) == 1
    assert requests[0].get_header('Range') == 'bytes=0-0'
    assert requests[0].get_header('Authorization') is None


def test_devtools_publish_splits_existing_tested_inventory(sealed_devtools, monkeypatch):
    from host.lifecycle import target_publish as publisher
    from webapp.runtime.CinterForgePaths import DEVTOOLS_COMPONENTS, devtools_component
    builds, native, entries = sealed_devtools
    published = {}

    def capture(builds, *, target, files, document, **kwargs):
        published[target] = (files, document)
        return {'target': target, 'artifacts': document['artifacts']}

    monkeypatch.setattr(publisher, '_publish_files', capture)
    publisher.publish_devtools(builds, channel='beta')
    assert set(published) == {'devtools-' + name for name in DEVTOOLS_COMPONENTS}
    seen = set()
    for target, (files, document) in published.items():
        filename, archive = next(iter(files.items()))
        assert filename == 'CinterForgeTerminal-' + target + '.zip'
        assert publisher._sha(archive) == document['artifacts'][filename]['sha256']
        with zipfile.ZipFile(archive) as z:
            members = json.loads(z.read('release-manifest.json'))['files']
            assert members
            assert not seen.intersection(members)
            for member, detail in members.items():
                assert devtools_component(member) == target.removeprefix('devtools-')
                assert detail['sha256'] == entries[member]['sha256']
                assert detail['mode'] == entries[member]['mode']
            seen.update(members)
    assert seen == set(entries)
    assert not (builds / 'Applications/CinterForgeTerminal/Distribution/CinterForgeTerminal-devtools.zip').exists()
    published.clear()
    # Scoped publication reuses the already sealed component; no other ZIPs.
    publisher.publish_devtools(builds, channel='beta', component='win')
    assert set(published) == {'devtools-win'}


def test_devtools_selected_install_does_not_download_other_components(sealed_devtools, monkeypatch):
    from host.lifecycle import target_publish as publisher
    from host.lifecycle import universal_package as up
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeDevTools as sdk
    import shutil
    builds, native, entries = sealed_devtools
    published = {}

    def capture(builds, *, target, files, document, **kwargs):
        filename, archive = next(iter(files.items()))
        component = target.removeprefix('devtools-')
        published[component] = (archive, dict(document['artifacts'][filename],
            filename=filename, release=up.HOST_RELEASE, component=component))
        return {'target': target}

    monkeypatch.setattr(publisher, '_publish_files', capture)
    publisher.publish_devtools(builds, channel='beta')
    consumer = native.parent / 'Consumer'
    monkeypatch.setattr(sdk, 'application_root', lambda: consumer)
    monkeypatch.setattr(sdk, '_verify_native_devtools', lambda destination: True)
    requested = []
    downloads = []
    monkeypatch.delenv('CINTER_DEVTOOLS_DISTRIBUTION', raising=False)
    beta = 'https://cinterforge.ucreg.io/CinterForgeTerminal/Distribution/beta'

    def manifest(release, *, distribution, component):
        assert distribution == beta
        requested.append(component)
        return published[component][1], distribution

    def download(url, pending, **kwargs):
        assert url.startswith(beta + '/')
        source = next(path for path, entry in published.values() if url.endswith('/' + entry['filename']))
        pending.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, pending)
        downloads.append(source.name)

    monkeypatch.setattr(sdk, '_public_manifest', manifest)
    monkeypatch.setattr(sdk, '_download_public_devtools', download)
    assert sdk._install_devtools_components(builds, component='win', confirm=False) == 0
    assert requested == ['win']
    assert downloads == ['CinterForgeTerminal-devtools-win.zip']
    assert (consumer / 'Toolchains/Windows/MSYS2/ucrt64/bin/ffmpeg.exe').is_file()
    assert not (consumer / 'Toolchains/mac').exists()
    receipt = builds / 'Applications/CinterForgeTerminal/DevTools/current'
    assert (receipt / 'win/stage-receipt.json').is_file()
    assert not (receipt / 'stage-receipt.json').exists()
    downloads.clear()
    assert sdk._install_devtools_components(builds, component='all', confirm=False) == 0
    assert 'CinterForgeTerminal-devtools-win.zip' not in downloads
    assert len(downloads) == 6
    assert set(json.loads((receipt / 'stage-receipt.json').read_text())['files']) == set(entries)
    wrong_archive, wrong_artifact = published['win']
    with pytest.raises(RuntimeError, match='different component'):
        sdk._stage_devtools_zip(wrong_archive, receipt / 'mac', up.HOST_RELEASE,
                               dict(wrong_artifact, component='mac'))


@pytest.mark.parametrize('kind,folder,name,prefix,index', [
    ('assets', 'Assets', 'Artwork/Cover.png', 'cinterforge/assets',
     'cinterforge/assets/index.json'),
    ('stories', 'Projects', 'STORY-Test/Data/layout.json',
     'InteractiveFiction/Projects', 'InteractiveFiction/Projects.json'),
    ('content', '', 'SharedCode/tool.sh',
     'cinterforge/BuildsContent/Files', 'cinterforge/BuildsContent/index.json'),
])
def test_terminal_private_library_commands(tmp_path, monkeypatch, kind, folder,
                                           name, prefix, index):
    import runpy
    from urllib.error import HTTPError
    from host.lifecycle import library_sync as library

    store = {}
    transfers = []
    author = tmp_path / 'Author' / 'CinterForge'
    recipient = tmp_path / 'Recipient' / 'CinterForge'
    author_builds = tmp_path / 'Author' / 'Builds'
    recipient_builds = tmp_path / 'Recipient' / 'Builds'
    monkeypatch.delenv('CINTERFORGE_PROJECTS_ROOT', raising=False)
    monkeypatch.delenv('CINTERFORGE_ASSETS_CLOUDFLARE_PREFIX', raising=False)
    monkeypatch.delenv('CINTERFORGE_SETUP_DISABLE_UPLOADS', raising=False)

    def configure(path, provider, *, required_bucket):
        assert provider == 'auto' and required_bucket == 'cdn-assets-dev'
        return {'object_prefix': 'cinterforge'}

    def request(cfg, method, key):
        if method == 'DELETE':
            del store[key]
            return 204, {}, b''
        assert method == 'GET'
        if key not in store:
            raise HTTPError(key, 404, 'Missing', {}, None)
        return 200, {}, store[key]

    def put(cfg, key, path):
        transfers.append(('put', key))
        store[key] = path.read_bytes()

    def get(cfg, key, path, expected_size):
        transfers.append(('get', key))
        assert len(store[key]) == expected_size
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(store[key])
        return hashlib.sha256(store[key]).hexdigest()

    checks = []
    monkeypatch.setattr(library, 'require_publish_service', lambda: checks.append('publish'))
    monkeypatch.setattr(library.r2, '_load_config', configure)
    monkeypatch.setattr(library.r2, '_request', request)
    monkeypatch.setattr(library.r2, '_put_file', put)
    monkeypatch.setattr(library.r2, '_get_file', get)
    monkeypatch.setattr(library.r2, '_list_remote', lambda cfg, prefix: {
        key[len(prefix)+1:]: {'size': len(data), 'etag': hashlib.sha256(data).hexdigest()}
        for key, data in store.items() if key.startswith(prefix+'/')})
    monkeypatch.setattr(library.r2, '_cache_purge_settings', lambda cfg: None)
    monkeypatch.setattr(library.r2, 'purge_bucket_cache', lambda cfg: None)

    def run(action, root, builds, *options):
        monkeypatch.setenv('CINTERFORGE_ROOT', str(root))
        monkeypatch.setenv('CINTER_BUILDS_ROOT', str(builds))
        driver = runpy.run_path(str(REPO / 'Cinter'))
        before = len(checks)
        result = driver['main']([action, kind, 'internal', *options])
        assert len(checks) == before + (action == 'publish')
        return result

    content_files = ('Templates/SVG/Current.svg', 'Templates/RAG/cinter/records.jsonl',
                     'RAG/corpus/records.jsonl',
                     'SharedCode/Steam/steamworks_sdk_163/sdk/public/steam/steam_api.h',
                     'SharedCode/Steam/steamworks_sdk_163/sdk/redistributable_bin/steam_api.dll',
                     'SharedCode/CraftMaster/ui/www/index.html')
    tooling_files = (
        'SharedCode/Steam/steamworks_sdk_163/sdk/tools/ContentBuilder/content/CinterForge.app/Contents/MacOS/CinterForge',
        'SharedCode/Steam/steamworks_sdk_163/sdk/tools/ContentBuilder/builder_osx/Frameworks/Breakpad.framework/Versions/A/Breakpad',
        'SharedCode/CraftMaster/ui/www/Data/private.json',
    )
    registry_files = ('Registry/Input/Example/Cards.csv',
                      'Registry/RawData/Example/source.json',
                      'Registry/Output/Cards.zip', 'Registry/UCReg/RawImages/image.jpg',
                      'Registry/UCReg/Database/data.db', 'Registry/UCReg/RawData/old.json',
                      'SharedCode/Deprecated/Instacard/Registry/Baseball/2017/TOPP/1939/description.md')
    generated_templates = ('Templates/Output/CONV-CINTER.jpg',
                           'Templates/Installers/CONV-CINTER.jpg',
                           'Templates/Manifest/template_generation_report.json',
                           'Templates/Legacy.jpg')
    excluded_files = ('Intermediates/RAG/generated.json', 'RegistryBackup/file.json',
                      'RAGBackup/file.json', 'Logs/Registry/update.log')
    local_logs = ('Registry/Logs/update.log', 'Registry/UCReg/registry_cron.log',
                  'RAG/minecraft/datagen_attempt_1.log', 'RAG/minecraft/logs/latest.log')
    if kind == 'content':
        for top in library.CONTENT_FOLDERS:
            (author_builds/top).mkdir(parents=True)
        assert library.CONTENT_FOLDERS == ('Templates', 'SharedCode', 'Lagomorph', 'Research',
                                          'RAG')
        for rel in (*content_files, *registry_files, *excluded_files, *local_logs, *generated_templates):
            path = author_builds / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(rel.encode())
        for rel in tooling_files[:2]:
            path = author_builds / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(b'local publishing tool')
        private = tmp_path / 'PrivateDocuments'
        private.mkdir()
        (private / 'private.json').write_bytes(b'not shared')
        data_mount = author_builds / 'SharedCode/CraftMaster/ui/www/Data'
        data_mount.parent.mkdir(parents=True, exist_ok=True)
        frameworks = author_builds / 'SharedCode/Steam/steamworks_sdk_163/sdk/tools/ContentBuilder/Frameworks'
        try:
            data_mount.symlink_to(private, target_is_directory=True)
            frameworks.symlink_to('MacOS/Frameworks', target_is_directory=True)
        except (OSError, NotImplementedError):
            # Windows may not grant symlink creation to the test account.
            # The same exclusion must hold for regular local-only content.
            if not data_mount.is_symlink():
                data_mount.mkdir()
                (data_mount / 'private.json').write_bytes(b'not shared')
        assert not any(rel in library.inventory(author_builds, 'content')['files'] for rel in tooling_files)
    source = (author_builds if kind == 'content' else author / folder) / name
    source.parent.mkdir(parents=True,exist_ok=True)
    source.write_bytes(b'first revision')
    story_scratch = (
        'STORY-Test/Source/Intermediates/SiteBuild/Site-build-retained/previous-Site/media/benzene_compound.png',
        'STORY-Test/Intermediates/SiteBuild/Site-build-active/previous-Site/media/item.png',
        'STORY-Test/Source/Repository/zork/.git/index',
        'STORY-Test/Source/Repository/worktree/.git',
    )
    retained_story_files = (
        'STORY-Test/Source/Intermediates/reference.ulx',
        'STORY-Test/Intermediates/semantic.json',
        'STORY-Test/Site/index.html',
        'STORY-Test/Game/index.html',
    )
    if kind == 'stories':
        for rel in story_scratch:
            path = author / folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if hasattr(os, 'mkfifo'):
                os.mkfifo(path)
            else:
                path.write_bytes(b'disposable build scratch')
        for rel in retained_story_files:
            path = author / folder / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_bytes(rel.encode())
    if kind=='content': source.chmod(0o755)
    (source.parent / '.DS_Store').write_bytes(b'ignored metadata')
    legacy = author_builds / 'Assets' / 'LegacyOnly.png'
    legacy.parent.mkdir(parents=True)
    legacy.write_bytes(b'old location')
    assert run('publish', author, author_builds) == 0
    assert set(store) == ({prefix + '/' + name, index} |
                          ({prefix + '/' + rel for rel in content_files} if kind == 'content' else set()) |
                          ({prefix + '/' + rel for rel in retained_story_files} if kind == 'stories' else set()))
    assert json.loads(store[index]) == library.inventory(author_builds if kind=='content' else author / folder, kind)
    # The historical receipt is intentionally shared with the CraftMaster CLI.
    receipt = author_builds / 'Applications/CinterForgeCraftMaster/Sync' / (
        'Stories-internal.json' if kind == 'stories' else
        kind + '-' + hashlib.sha256(b'internal').hexdigest() + '.json')
    assert json.loads(receipt.read_text()) == json.loads(store[index])
    if kind == 'content':
        # Legacy publication and local receipt both contain machine-generated
        # files with different bytes. Neither may block an authored sync.
        doc = json.loads(store[index])
        old_receipt = json.loads(receipt.read_text())
        for rel in generated_templates:
            remote_bytes = b'remote generated output'
            store[prefix + '/' + rel] = remote_bytes
            doc['files'][rel] = {'sha256': hashlib.sha256(remote_bytes).hexdigest(),
                                 'bytes': len(remote_bytes), 'mode': 0o644}
            old_receipt['files'][rel] = {'sha256': 'a'*64, 'bytes': 1, 'mode': 0o644}
        store[index] = json.dumps(doc).encode()
        receipt.write_text(json.dumps(old_receipt))
    if kind == 'stories':
        doc = json.loads(store[index])
        for rel in story_scratch:
            data = b'old scratch'
            store[prefix + '/' + rel] = data
            doc['files'][rel] = {'sha256': hashlib.sha256(data).hexdigest(), 'bytes': len(data)}
        store[index] = json.dumps(doc).encode()
        before = dict(store)
    assert run('setup', recipient, recipient_builds) == 0
    destination = (recipient_builds if kind=='content' else recipient / folder) / name
    assert destination.read_bytes() == b'first revision'
    if kind == 'stories':
        assert store == before
        for rel in story_scratch:
            assert not (recipient / folder / rel).exists()
            assert (author / folder / rel).exists()
        for rel in retained_story_files:
            assert (recipient / folder / rel).read_bytes() == rel.encode()
    if kind=='content':
        assert destination.stat().st_mode & 0o777 == 0o755
        assert all((recipient_builds/top).is_dir() for top in library.CONTENT_FOLDERS)
        for rel in content_files:
            assert (recipient_builds / rel).read_bytes() == rel.encode()
        assert not (recipient_builds / 'Registry').exists()
        for rel in generated_templates:
            assert library.ignored('content', rel)
            assert not (recipient_builds / rel).exists()
            # Setup must not overwrite existing local generated output either.
            target = recipient_builds / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(b'recipient generated output')
        legacy = library.manifest('content', {
            'Registry/Output/Cards.zip': {'sha256': 'a'*64, 'bytes': 1, 'mode': 0o644},
            'Registry/UCReg/': library.DIR,
        })
        assert library.validate('content', legacy) == library.manifest('content', {})
        for rel in tooling_files:
            legacy['files'][rel] = {'sha256': 'a'*64, 'bytes': 1, 'mode': 0o644}
            assert not (recipient_builds / rel).exists()
            assert library.ignored('content', rel)
        filtered = library.validate('content', legacy)
        assert not filtered['files']
        nested_registry = registry_files[-1]
        legacy['files'][nested_registry] = {'sha256': 'a'*64, 'bytes': 1, 'mode': 0o644}
        legacy['directories'].append(str(Path(nested_registry).parent.as_posix()))
        assert nested_registry not in library.validate('content', legacy)['files']
        assert not any('/Instacard/Registry' in name for name in
                       library.validate('content', legacy)['directories'])
        assert all(not library.ignored('content', rel) for rel in content_files)
        # Unexpected links remain errors; the exclusion is not a global bypass.
        unexpected = author_builds / 'SharedCode/UnexpectedLink'
        try:
            unexpected.symlink_to(private, target_is_directory=True)
        except (OSError, NotImplementedError):
            pass
        else:
            with pytest.raises(RuntimeError, match='Linked library member'):
                library.inventory(author_builds, 'content')
            unexpected.unlink()

        for rel in local_logs:
            assert not (recipient_builds / rel).exists()
            assert library.ignored('content', rel)
        for rel in ('Applications/Bad', 'RAG', *excluded_files):
            assert not (recipient_builds / rel).is_file()
            bad = library.manifest('content', {rel: {'sha256': 'a'*64, 'bytes': 1, 'mode': 0o644}})
            with pytest.raises(ValueError, match='Outside Builds content scope'):
                library.validate('content', bad)
        for rel in ('RegistryBackup', 'RAGBackup', 'Intermediates/RAG', 'Logs'):
            bad = library.manifest('content', {rel + '/': library.DIR})
            with pytest.raises(ValueError, match='Outside Builds content scope'):
                library.validate('content', bad)
    assert not (recipient_builds / 'Assets').exists()
    transfers.clear()
    assert run('publish', author, author_builds) == 0
    assert run('setup', recipient, recipient_builds) == 0
    assert not transfers

    source.write_bytes(b'updated revision')
    assert run('publish', author, author_builds) == 0
    assert run('setup', recipient, recipient_builds) == 0
    assert destination.read_bytes() == b'updated revision'
    if kind == 'content':
        for rel in generated_templates:
            assert rel not in json.loads(store[index])['files']
            assert rel not in json.loads(receipt.read_text())['files']
            assert (author_builds / rel).read_bytes() == rel.encode()
            assert (recipient_builds / rel).read_bytes() == b'recipient generated output'
            assert store[prefix + '/' + rel] == b'remote generated output'
            assert not any(key == prefix + '/' + rel for _, key in transfers)
    if kind == 'stories':
        assert set(json.loads(store[index])['files']) == {name, *retained_story_files}
        assert all(store[prefix + '/' + rel] == before[prefix + '/' + rel] for rel in story_scratch)
    assert [item for item in transfers if item[0] == 'put'] == [
        ('put', prefix + '/' + name), ('put', index)]

    source.write_bytes(b'author edit')
    destination.write_bytes(b'recipient edit')
    assert run('publish', author, author_builds) == 0
    with pytest.raises(RuntimeError, match='conflicts'):
        run('setup', recipient, recipient_builds)
    assert destination.read_bytes() == b'recipient edit'
    assert store[prefix + '/' + name] == b'author edit'
    assert not list((recipient / 'Intermediates/CinterForgeTerminal').glob('Library-*'))


def test_private_library_cli_does_not_start_vm_or_publish_publicly(tmp_path, monkeypatch):
    import runpy
    from host.lifecycle import library_sync as library
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'CinterForge'))
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(tmp_path / 'Builds'))
    driver = runpy.run_path(str(REPO / 'Cinter'))
    monkeypatch.setattr(driver['platform'], 'system', lambda: 'Darwin')

    def unexpected(*args, **kwargs):
        pytest.fail('Library command must not access VM or R2 here')

    monkeypatch.setattr(driver['subprocess'], 'Popen', unexpected)
    monkeypatch.setattr(library.r2, '_load_config', unexpected)
    for action in ('setup', 'publish'):
        for kind in ('assets', 'stories', 'content'):
            with driver['_temporary_build_services']([action, kind, 'internal']):
                pass
            with pytest.raises(SystemExit) as exc:
                driver['main']([action, kind, 'beta'])
            assert exc.value.code == 2
    monkeypatch.setenv('CINTERFORGE_SETUP_DISABLE_UPLOADS', '1')
    with pytest.raises(RuntimeError, match='Publishing disabled'):
        driver['main'](['publish', 'assets', 'internal'])


@pytest.mark.parametrize('system,arch,folder', [('mac','arm64','macos-arm64'),
    ('win','x64','windows-x64'), ('linux','x64','linux-x64')])
@pytest.mark.parametrize('mode', ['installed', 'developer'])
def test_installed_if_context_selects_standalone_compiler(tmp_path, monkeypatch, system, arch, folder, mode):
    monkeypatch.syspath_prepend(str(REPO/'webapp'))
    from runtime import CinterForgeDevTools as devtools
    import sys
    import shutil
    storage = tmp_path / ('Builds' if mode == 'developer' else 'Storage')
    storage.mkdir()
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', mode)
    monkeypatch.delenv('CINTERFORGE_LOCAL_DEV', raising=False)
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(tmp_path/'Builds'))
    root = storage/'RuntimeEnv'
    bundle = root/'python/iftoolchain'
    tools = bundle/'Tools'
    suffix = '.exe' if system == 'win' else ''
    home = tools/'Inform7'
    def put(path, content='fixture'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content); path.chmod(0o755)
        return path
    # Use the real Server path resolver in both closures. The tools are
    # structural fixtures: the platform-specific native launcher is not run.
    source = REPO.parent/'CinterForgeServer'
    for checkout in (bundle/'CinterForgeServer', tmp_path/'CinterForgeServer'):
        for name in ('cf/io/CinterIO.py', 'cf/ifserver/engine/build_layout.py',
                     'cf/ifserver/maintenance/story_build.py', 'CinterCore.py'):
            target=checkout/name
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source/name, target)
    put(tools/'manifest.json', '{}')
    (home/'Internal').mkdir(parents=True)
    for name in ('inform6', 'inform7', 'inblorb'):
        put(home/'Compilers'/(name+suffix), 'bundled 6.41' if name == 'inform6' else 'fixture')
    put(tools/'bin'/('dot'+suffix))
    standalone = put(tools/'Inform'/folder/('inform6'+suffix), 'standalone 6.44')
    receipt = tools/'Inform/inform.json'
    def compiler_receipt(version):
        put(receipt, json.dumps({'tools': [{'kind': 'inform6', 'file': folder+'/inform6'+suffix,
            'probe_returncode': 0, 'probe': 'Inform '+version}]}))
    monkeypatch.setattr(devtools, '_server_environment_target', lambda: (system,arch))
    monkeypatch.setattr(devtools, '_server_environment_receipt', lambda root: {'artifact': {'platform': system, 'arch': arch}})
    monkeypatch.setattr(devtools, '_verify_server_environment', lambda *args: True)
    compiler_receipt('6.41')
    with pytest.raises(RuntimeError, match='standalone Inform 6.44'):
        devtools.runtime_if_context(root, storage)
    compiler_receipt('6.44')
    _, server, env = devtools.runtime_if_context(root, storage)
    assert env['CINTERFORGE_INFORM6'] == str(standalone)
    assert env['CINTERFORGE_INFORM_HOME'] == str(home)

    assert server == (tmp_path/'CinterForgeServer' if mode == 'developer' else bundle/'CinterForgeServer')
    script = ('from cf.ifserver.engine.build_layout import if_intermediates_root; '
              'from cf.io.CinterIO import cinterforgeSourceRootPath; '
              'print(cinterforgeSourceRootPath()); print(if_intermediates_root(None))')
    result = subprocess.run([sys.executable, '-B', '-c', script], cwd=server,
                            env=env, text=True, capture_output=True, check=True)
    assert result.stdout.splitlines() == [str(server), str(storage/'InteractiveFiction/Intermediates')]
    # Installed mode must never bind a sibling developer checkout, even with
    # a stale producer flag. Developer mode cannot select a different Builds.
    wrong=dict(env, CINTER_TERMINAL_RUNTIME_MODE='installed', CINTERFORGE_LOCAL_DEV='1',
               PYTHONPATH=str(tmp_path/'CinterForgeServer'))
    result=subprocess.run([sys.executable, '-B', '-c', script], cwd=tmp_path/'CinterForgeServer',
                          env=wrong, text=True, capture_output=True)
    assert result.returncode and 'Invalid packaged IF toolchain root' in result.stderr
    if mode == 'developer':
        wrong=dict(env, CINTER_BUILDS_ROOT=str(tmp_path/'Other/Builds'))
        result=subprocess.run([sys.executable, '-B', '-c', script], cwd=server,
                              env=wrong, text=True, capture_output=True)
        assert result.returncode and 'Invalid packaged IF toolchain root' in result.stderr
        with pytest.raises(RuntimeError, match='shared Builds directory'):
            devtools.runtime_if_context(root, tmp_path/'Other/Builds')


def test_shared_babylon_setup_and_code_preview(tmp_path):
    from host.lifecycle import assets_dependency as assets
    from host.codeoss import producer

    builds = tmp_path / 'Builds'
    source = assets.provision_asset_dependencies(builds)
    assert source == (REPO.parent / 'CinterForgeServer/cf/ifserver/resources/Code/'
                      'IFPlayer/Runtime/Libs/vendor/babylon/9.26.1')
    assert assets.asset_dependencies_ready(builds)
    assert not builds.exists()
    vendor = tmp_path / 'code-preview/vendor'
    producer._stage_preview_babylon(builds, vendor)
    producer._validate_preview_babylon(vendor)
    assert not builds.exists()
    for name in assets.PIN_FILES:
        assert (vendor / name).read_bytes() == producer._preview_babylon_bytes(
            (source / name).read_bytes())


def test_shared_babylon_rejects_missing_or_corrupt_owner_without_cache(tmp_path, monkeypatch):
    from host.lifecycle import assets_dependency as assets

    builds = tmp_path / 'Builds'
    source = tmp_path / 'server-babylon'
    source.mkdir()
    monkeypatch.setattr(assets, 'babylon_source', lambda builds: source)
    assert not assets.asset_dependencies_ready(builds)
    with pytest.raises(FileNotFoundError, match='Missing Server-owned Babylon'):
        assets.provision_asset_dependencies(builds)
    (source / assets.PIN_FILES[0]).write_bytes(b'corrupt')
    assert not assets.asset_dependencies_ready(builds)
    with pytest.raises(RuntimeError, match='SHA-256 mismatch'):
        assets.provision_asset_dependencies(builds)
    assert not builds.exists()


@pytest.mark.parametrize('damage', ['none', 'extra', 'missing', 'hash', 'receipt', 'bad_json'])
def test_asset_engine_build_replaces_invalid_generated_output(tmp_path, monkeypatch, capsys, damage):
    from host.lifecycle import assets_dependency as assets

    builds = tmp_path / 'Builds'
    src = tmp_path / 'source'
    browser = tmp_path / 'browser'
    voxel = tmp_path / 'voxel'

    def put(path, content):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content)
        return path

    for name, relative in assets._SOURCE_LOCATIONS.items():
        put(src / relative, name.encode())
    for name in assets.PIN_FILES:
        put(browser / name, name.encode())
    pins = {'assets': {name: {'sha256': assets.digest(browser / name)}
                       for name in assets.PIN_FILES}}
    web = {name: put(voxel / name, name.encode()) for name in
           ('voxel/index.html', 'voxel/dist/bundle.js', 'voxel/cinterforge/cinterforge_bridge.js')}
    monkeypatch.setattr(assets, 'source_root', lambda: src)
    monkeypatch.setattr(assets, '_pins', lambda: pins)
    monkeypatch.setattr(assets, 'provision_asset_dependencies', lambda _: browser)
    monkeypatch.setattr(assets, 'build_voxel_browser', lambda _: voxel)
    monkeypatch.setattr(assets, '_voxel_web_files', lambda _: web)

    target = assets.build_asset_engine(builds)
    expected = {name: path.read_bytes() for name, path in assets.staged_terminal_assets(builds).items()}
    old_inode = target.stat().st_ino
    member = target / 'api/asset_gallery.py'
    if damage == 'extra':
        put(target / 'api/__pycache__/asset_gallery.pyc', b'extra')
    elif damage == 'missing':
        member.unlink()
    elif damage == 'hash':
        member.write_bytes(b'invalid')
    elif damage == 'receipt':
        (target / 'manifest.json').unlink()
    elif damage == 'bad_json':
        (target / 'manifest.json').write_text('{')
    if damage != 'none':
        with pytest.raises((RuntimeError, OSError, ValueError)) as err:
            assets.staged_terminal_assets(builds)
        if damage == 'extra':
            assert 'api/__pycache__/asset_gallery.pyc' in str(err.value)
        if damage == 'missing':
            assert 'api/asset_gallery.py' in str(err.value)
        # A missing authored input must still fail, without replacing any old output.
        source = src / assets._SOURCE_LOCATIONS['api/asset_gallery.py']
        content = source.read_bytes()
        source.unlink()
        with pytest.raises(FileNotFoundError):
            assets.build_asset_engine(builds)
        assert target.stat().st_ino == old_inode
        put(source, content)
    capsys.readouterr()
    assert assets.build_asset_engine(builds) == target
    output = capsys.readouterr().out
    assert ('Unchanged verified engine' if damage == 'none' else
            'Replacing invalid generated engine') in output
    assert (target.stat().st_ino == old_inode) == (damage == 'none')
    assert {name: path.read_bytes() for name, path in assets.staged_terminal_assets(builds).items()} == expected
    assert not target.with_name(assets.VERSION + '.previous-build').exists()
    assert list(target.parent.iterdir()) == [target]


def test_hfs_native_toolchain_mount(tmp_path, monkeypatch):
    from host.lagomorph import lagomorph_setup as setup, lagomorph_hfs_linux as worker
    from host.lifecycle import amd64_backend, three_samples
    from host.windows import windows_environment

    builds = tmp_path / 'Builds'
    scratch = builds / 'Intermediates'
    scratch.mkdir(parents=True)
    native = tmp_path / 'Application Support' / 'CinterForge'
    package = native / 'Toolchains/Linux/hfsutils/3.2.6-15' / setup.HFS_DEB_NAME
    package.parent.mkdir(parents=True)
    package.write_bytes(b'fixture package')
    docker = native / 'Toolchains/mac/env/bin/docker'
    docker.parent.mkdir(parents=True)
    docker.touch()
    monkeypatch.setattr(setup, 'application_root', lambda: native)
    monkeypatch.setattr(setup, 'HFS_DEB_SHA256', setup.sha256(package))
    monkeypatch.setattr(amd64_backend, 'require_managed_t_docker', lambda _: None)
    monkeypatch.setattr(amd64_backend, 'docker_bind_source', lambda p: str(p.resolve()))
    monkeypatch.setattr(three_samples, '_docker_image', lambda *args: 'fixture-image')
    monkeypatch.setattr(setup, '_classic_hfs_signature', lambda _: None)
    calls = []
    monkeypatch.setattr(windows_environment, '_run', lambda cmd, **kwargs:
                        calls.append(cmd) or SimpleNamespace(returncode=0))
    content = scratch / 'content'
    content.mkdir()
    setup._stage_hfs_linux(builds, scratch, [(content, scratch / 'disk.img', 'Test',
                                             setup.FLOPPY_BYTES, None)])
    assert f'type=bind,src={package.parent},dst=/hfs-package,readonly' in calls[0]
    assert calls[0][-2:] == ['--package-root', '/hfs-package']
    job_file = scratch / 'hfs-linux-job.json'
    job = json.loads(job_file.read_text())
    assert job['package'] == package.name
    assert job['images'][0]['image'] == 'Intermediates/disk.img'
    # The guest resolves the package against its separate mount, not Builds.
    package.write_bytes(b'corrupt')
    with pytest.raises(RuntimeError, match='checksum mismatch'):
        worker.assemble(builds, job_file, package.parent)
    job['package'] = '../escape.deb'
    job_file.write_text(json.dumps(job))
    with pytest.raises(RuntimeError, match='Unsafe Linux HFS job path'):
        worker.assemble(builds, job_file, package.parent)


def test_webview_cmake_uses_native_toolchains(tmp_path):
    import shutil
    cmake = shutil.which('cmake')
    if not cmake:
        pytest.skip('CMake required for native configure contract')
    toolchains = tmp_path / 'Application Support' / 'CinterForge' / 'Toolchains'
    source = toolchains / 'WebView/0.12.0/source'
    source.mkdir(parents=True)
    # Configure-only upstream target fixture, not native WebView acceptance.
    fixture = 'add_library(webview_core INTERFACE)\nadd_library(webview::core ALIAS webview_core)\n'
    (source / 'CMakeLists.txt').write_text(fixture)
    def configure(candidate, name):
        return subprocess.run([
            cmake, '-S', str(REPO), '-B', str(tmp_path / name),
            '-DCPH_BUILD_APPLICATION_SHELL=ON',
            '-DCPH_TOOLCHAINS_ROOT=' + str(toolchains),
            '-DCPH_WEBVIEW_SOURCE_DIR=' + str(candidate),
        ], capture_output=True, text=True)
    accepted = configure(source, 'accepted')
    assert accepted.returncode == 0, accepted.stdout + accepted.stderr
    wrong = tmp_path / 'Toolchains-other/WebView/0.12.0/source'
    wrong.mkdir(parents=True)
    (wrong / 'CMakeLists.txt').write_text(fixture)
    rejected = configure(wrong, 'rejected')
    assert rejected.returncode != 0
    assert 'Setup-provisioned Toolchains/WebView/0.12.0/source' in ' '.join(rejected.stderr.split())


def test_native_toolchain_consumers_and_directory_receipt(tmp_path, monkeypatch):
    from host.devtools import toolchain
    from host.lifecycle import terminal_probe, webview

    native = tmp_path / 'Application Support/CinterForge'
    builds = tmp_path / 'Builds'
    builds.mkdir()
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    msys = native / 'Toolchains/Windows/MSYS2'
    for relative in ('usr/bin/bash.exe', 'usr/bin/ls.exe', 'ucrt64/bin/g++.exe',
                     'ucrt64/bin/gcc.exe', 'ucrt64/bin/cmake.exe', 'ucrt64/bin/ninja.exe'):
        path = msys / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
    assert toolchain.stage_windows_msys2(builds) == msys
    assert terminal_probe.msys_root(builds) == msys
    source = native / 'Toolchains/WebView' / webview.TAG / 'source'
    relative = 'cmake/toolchains/x86_64-w64-mingw32.cmake'
    official = source / relative
    official.parent.mkdir(parents=True)
    official.write_text('# fixture\n')
    monkeypatch.setattr('platform.system', lambda: 'Darwin')
    generated = webview.upstream_windows_toolchain(builds, source)
    assert generated.is_relative_to(builds)
    assert str(official) in generated.read_text()
    obsolete = builds / 'Toolchains/WebView' / webview.TAG / 'source'
    (obsolete / relative).parent.mkdir(parents=True)
    (obsolete / relative).write_text('# obsolete\n')
    with pytest.raises(RuntimeError, match='native Toolchains'):
        webview.upstream_windows_toolchain(builds, obsolete)

    monkeypatch.setattr(terminal_probe, 'native', lambda: ('mac', 'arm64'))
    receipt = terminal_probe.run_native(builds)
    assert receipt['log'] == 'Logs/CinterForgeTerminal/terminal-directory-mac-arm64.log'
    assert terminal_probe.verify(builds, 'mac', 'arm64') == receipt
    location = terminal_probe.receipt_path(builds, 'mac', 'arm64')
    receipt['log'] = '../outside.log'
    location.write_text(json.dumps(receipt))
    with pytest.raises(RuntimeError, match='canonical native log'):
        terminal_probe.verify(builds, 'mac', 'arm64')


def test_server_acceptance_paths(tmp_path):
    from host.lifecycle import craftmaster_dependency as dependency
    builds = tmp_path / 'Builds'
    root = dependency.server_acceptance_root(builds)
    assert root == builds / 'CraftMaster/Acceptance/CinterForgeTerminal'
    with pytest.raises(RuntimeError) as error:
        dependency.server_test_fixture(builds)
    assert str(root / 'TestGrounds/fixture.json') in str(error.value)
    assert not (builds / 'Acceptance').exists()


@pytest.mark.parametrize('scenario', ['interrupted', 'legacy-orphans', 'wrong-prefix', 'missing-index', 'different-orphan', 'mode-only', 'interrupted-update'])
def test_content_incremental_publication(tmp_path, monkeypatch, scenario):
    """Actual Content synchronization with an object store that survives cancellation."""
    from urllib.error import HTTPError
    from host.lifecycle import library_sync as library
    wire = library.r2
    root = tmp_path / 'Builds'
    for folder in library.CONTENT_FOLDERS:
        (root / folder).mkdir(parents=True)
    first = 'Lagomorph/first.txt'
    second = 'Templates/SVG/second.svg'
    (root / second).parent.mkdir(parents=True, exist_ok=True)
    (root / first).write_bytes(b'first bytes')
    (root / second).write_bytes(b'second bytes')
    cfg = {'bucket': 'cdn-assets-dev', 'object_prefix': 'cdn-assets-dev',
           'endpoint_url': 'https://fixture.invalid'}
    prefix = 'cdn-assets-dev/BuildsContent/Files/'
    index = 'cdn-assets-dev/BuildsContent/index.json'
    store = {}
    puts, gets, reports = [], [], []
    fail_on = None

    def etag(data):
        return hashlib.sha256(data).hexdigest()

    def request(cfg, method, key):
        if method == 'DELETE':
            del store[key]
            return 204, {}, b''
        assert method == 'GET'
        if key not in store:
            raise HTTPError(key, 404, 'Missing', {}, None)
        return 200, {}, store[key]

    def listing(cfg, object_prefix):
        assert object_prefix + '/' == prefix
        return {key[len(prefix):]: {'size': len(data), 'etag': etag(data)}
                for key, data in store.items() if key.startswith(prefix)}

    def put(cfg, key, path):
        puts.append(key)
        if key == fail_on:
            raise KeyboardInterrupt()
        store[key] = path.read_bytes()

    def get(cfg, key, path, expected_size):
        gets.append(key)
        data = store[key]
        assert len(data) == expected_size
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return etag(data)

    monkeypatch.setattr(wire, '_request', request)
    monkeypatch.setattr(wire, '_list_remote', listing)
    monkeypatch.setattr(wire, '_put_file', put)
    monkeypatch.setattr(wire, '_get_file', get)
    monkeypatch.setattr(wire, '_cache_purge_settings', lambda cfg: None)
    monkeypatch.setattr(wire, 'purge_bucket_cache', lambda cfg: None)

    def publish():
        import tempfile
        with tempfile.TemporaryDirectory(dir=tmp_path) as work:
            scratch = Path(work)
            transport = library.R2Transport(cfg, 'internal', 'content', scratch, reports.append)
            return library.synchronize(root, root, 'content', 'internal', transport,
                                       'publish', scratch, report=reports.append)

    if scenario == 'wrong-prefix':
        store['BuildsContent/index.json'] = json.dumps(library.inventory(root, 'content')).encode()
        with pytest.raises(RuntimeError, match='manifest exists at bucket=.*key=BuildsContent/index.json'):
            publish()
        assert not puts and not gets
        return
    if scenario == 'legacy-orphans':
        store[prefix + first] = (root / first).read_bytes()
        store[prefix + second] = (root / second).read_bytes()
        publish()
        assert puts == [index]
        assert gets == [prefix + first, prefix + second]
    elif scenario == 'different-orphan':
        store[prefix + second] = b'other unindexed revision'
        with pytest.raises(RuntimeError, match='Unindexed or changed R2 content object'):
            publish()
        assert not puts and index not in store
        return
    elif scenario == 'interrupted-update':
        publish()
        original_index = store[index]
        (root / first).write_bytes(b'changed first')
        (root / second).write_bytes(b'changed second')
        fail_on = prefix + second
        with pytest.raises(KeyboardInterrupt):
            publish()
        assert store[index] == original_index
        puts.clear()
        gets.clear()
        fail_on = None
        publish()
        assert puts == [prefix + second, index]
        assert gets == [prefix + second]
        assert any('1 uploads, 1 verified objects reused' in line for line in reports)
    elif scenario == 'interrupted':
        fail_on = prefix + second
        with pytest.raises(KeyboardInterrupt):
            publish()
        assert index not in store and prefix + first in store
        puts.clear()
        gets.clear()
        fail_on = None
        publish()
        assert puts == [prefix + second, index]
        assert gets == [prefix + second]
        assert any('1 uploads, 1 verified objects reused' in line for line in reports)
    else:
        publish()
        puts.clear()
        gets.clear()
        if scenario == 'missing-index':
            del store[index]
            with pytest.raises(RuntimeError, match='Previously synchronized Content manifest is missing'):
                publish()
            assert not puts and not gets
            return
        if os.name == 'nt':
            pytest.skip('POSIX permission mode test')
        (root / first).chmod(0o755 if (root / first).stat().st_mode & 0o777 != 0o755 else 0o644)
        publish()
        assert puts == [index]
        assert not gets

    assert json.loads(store[index]) == library.inventory(root, 'content')
    puts.clear()
    gets.clear()
    publish()
    assert not puts and not gets
    # One real content change does not cause the other file to be transferred.
    (root / first).write_bytes(b'new first revision')
    publish()
    assert puts == [prefix + first, index]
    assert gets == [prefix + first]
    puts.clear()
    gets.clear()
    publish()
    assert not puts and not gets


def test_mac_linuxkit_installed_path_matches_server_sdk(tmp_path):
    from host.mac.mac_app import _stage_linuxkit_guest
    from webapp.runtime.CinterForgePaths import MAC_BEDROCK_GUEST

    sdk = load_module('bedrock_access_path_contract', REPO.parent /
                      'CinterForgeServer/ServerSDK/Bedrock/CinterForgeBedrockAccess.py')
    builds = tmp_path / 'Builds'
    guest = builds / MAC_BEDROCK_GUEST
    for name in ('CinterBDSVM', 'CinterBDSNetRelay', 'cinter-bds-kernel',
                 'cinter-bds-initrd.img', 'cinter-bds-cmdline',
                 'GuestRuntime/glibc-x86_64/ld-linux-x86-64.so.2',
                 'GuestRuntime/cinter-nethernet-probe'):
        member = guest / name
        member.parent.mkdir(parents=True, exist_ok=True)
        member.write_bytes(b'path-contract fixture')
    (guest / 'run-mac-bds.sh').write_text('CinterBDSNetRelay CINTER_BDS_PROPERTY_PORTS_V1')
    embedded = tmp_path / 'Terminal.app/Contents/Resources/Builds'
    retired = embedded / 'CinterForgeServer/Dependencies/LinuxKit/mac/arm64'
    retired.mkdir(parents=True)
    (retired / 'run-mac-bds.sh').write_text('obsolete')
    _stage_linuxkit_guest(builds, embedded)
    assert not retired.exists()
    run = tmp_path / 'Run'
    run.mkdir()
    for name in ('bedrock_server', 'server.properties'):
        (run / name).touch()
    for root in (builds, embedded):
        assert sdk.mac_bedrock_run_command(root, run) == (
            ['/bin/sh', str(root / MAC_BEDROCK_GUEST / 'run-mac-bds.sh'), str(run)], {})
    (embedded / MAC_BEDROCK_GUEST / 'CinterBDSNetRelay').unlink()
    with pytest.raises(RuntimeError, match='networking dependency missing'):
        sdk.mac_bedrock_run_command(embedded, run)


def test_local_application_repair_from_distribution(tmp_path, monkeypatch):
    import stat
    paths = load_module('native_paths', REPO / 'webapp/runtime/CinterForgePaths.py')
    monkeypatch.setattr(paths.platform, 'system', lambda: 'Linux')
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'Native'))
    source = tmp_path / 'Media/CinterForge Terminal'
    builds = source / 'Builds'
    builds.mkdir(parents=True)
    data = b'local bundled content'
    member = builds / 'Payload.dat'
    member.write_bytes(data)
    member.chmod(0o644)
    (source / 'InstallManifest.json').write_text(json.dumps({
        'schema': 'cinterforge.native-install.v1', 'release': '2026.11.23', 'platform': 'linux',
        'files': [{'path': 'Builds/Payload.dat', 'bytes': len(data), 'mode': 0o644,
                   'sha256': hashlib.sha256(data).hexdigest()}]}))
    dest = paths.repair_application_from_bundle(builds)
    assert (dest / 'Builds/Payload.dat').read_bytes() == data
    old = (dest / 'Builds/Payload.dat').stat().st_mtime_ns
    assert paths.repair_application_from_bundle(dest / 'Builds') == dest
    assert (dest / 'Builds/Payload.dat').stat().st_mtime_ns == old
    (dest / 'Builds/Payload.dat').write_bytes(b'damaged')
    assert paths.repair_application_from_bundle(builds) == dest
    assert (dest / 'Builds/Payload.dat').read_bytes() == data
    member.unlink()
    with pytest.raises(RuntimeError, match='local distribution media'):
        paths.repair_application_from_bundle(builds)


@pytest.mark.parametrize('operation,expected', [
    ('run', ['build', 'open']), ('debug', ['build', 'browser']),
    ('all', ['pull', 'content', 'java-refresh', 'build']),
])
def test_dev_commands_delegate_without_publication(tmp_path, monkeypatch, operation, expected):
    from host.lifecycle import development as dev
    commands = []
    monkeypatch.setattr(dev, 'require_dev_prerequisites', lambda *args, **kwargs: None)
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev, 'run', lambda cwd, *args, **kwargs: commands.append(args))
    from host.lifecycle import craftmaster_dependency
    monkeypatch.setattr(craftmaster_dependency, 'refresh_craftmaster_java',
                        lambda builds: commands.append(('java-refresh',)))
    assert dev.command(tmp_path / 'CinterForgeTerminal', tmp_path / 'Builds', [operation, 'dev']) == 0
    observed = []
    for command in commands:
        if str(command[0]).endswith('/Cinter'):
            observed.append(command[1])
        elif command[0] == 'java-refresh':
            observed.append('java-refresh')
        elif command[0] == '/usr/bin/open':
            observed.append('open')
        elif '--debug-browser' in command:
            assert command[-2:] == ('--builds', tmp_path / 'Builds')
            observed.append('browser')
    assert observed == expected



@pytest.mark.parametrize('operation', ['all', 'build'])
def test_dev_webview_provisioned_before_native_build(tmp_path, monkeypatch, operation):
    import io
    import sys
    import tarfile
    from host.lifecycle import development as dev, webview, craftmaster_dependency
    from webapp.runtime import CinterForgeCardService
    from contextlib import nullcontext
    builds = tmp_path / 'Builds'
    builds.mkdir()
    native = tmp_path / 'Native'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    repo = tmp_path / 'CinterForgeTerminal'
    for name in dev.REQUIRED:
        (tmp_path / name).mkdir()
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev.platform, 'machine', lambda: 'arm64')
    monkeypatch.setattr(dev, 'mac_devtools_ready', lambda *args: True)
    monkeypatch.setattr(dev, 'mac_vm_tools_ready', lambda *args: True)
    monkeypatch.setattr(dev, 'require_dev_java_consent', lambda *args, **kwargs: None)
    monkeypatch.setattr(dev, 'managed_build_environment', lambda *args: (Path(sys.executable), dict(os.environ)))
    monkeypatch.setattr(CinterForgeCardService, 'developer_stage_lock', lambda *args, **kwargs: nullcontext())
    monkeypatch.setattr(dev, 'require_stopped_developer_runtime', lambda: None)
    monkeypatch.setattr(dev, 'stage_development_app', lambda *args: None)
    monkeypatch.setattr(craftmaster_dependency, 'refresh_craftmaster_java', lambda *args: None)
    cache = builds / 'Intermediates/CinterForgeTerminal/WebView' / f'webview-{webview.TAG}.tar.gz'
    cache.parent.mkdir(parents=True)
    with tarfile.open(cache, 'w:gz') as archive:
        data = b'add_library(webview_core INTERFACE)\n'
        member = tarfile.TarInfo(f'webview-{webview.TAG}/CMakeLists.txt')
        member.size = len(data)
        archive.addfile(member, io.BytesIO(data))
    source = native / 'Toolchains/WebView' / webview.TAG / 'source'
    calls = []
    def run(cwd, *args, **kwargs):
        if '-c' in args:
            calls.append('setup-webview')
            # Execute the same owner operation as the subprocess, using a real cached archive.
            assert 'repair=True' in args[args.index('-c') + 1]
            assert kwargs['env']['CINTERFORGE_ROOT'] == str(native)
            webview.provision(builds, repair=True)
        else:
            calls.append(str(args[0]))
            assert webview.provision(builds) == source
            if str(args[0]) == '/usr/bin/xcodebuild':
                executable = builds / dev.APP / 'Contents/MacOS/CinterForgeTerminal'
                executable.parent.mkdir(parents=True, exist_ok=True)
                executable.write_bytes(b'test')
    monkeypatch.setattr(dev, 'run', run)
    with pytest.raises(webview.SourceStageUnavailable, match='build dev'):
        dev.require_dev_prerequisites(repo, builds, allow_install=False)
    assert not source.exists() and not calls
    assert dev.command(repo, builds, [operation, 'dev']) == 0
    assert calls[0] == 'setup-webview' and calls.count('setup-webview') == 1
    receipt = source / 'manifest.json'
    original = receipt.read_bytes(), receipt.stat().st_mtime_ns
    assert dev.require_dev_prerequisites(repo, builds, allow_install=False) == source
    assert dev.command(repo, builds, [operation, 'dev']) == 0
    assert calls.count('setup-webview') == 1
    assert (receipt.read_bytes(), receipt.stat().st_mtime_ns) == original
    (source / 'CMakeLists.txt').write_text('damaged')
    with pytest.raises(webview.SourceStageUnavailable):
        dev.require_dev_prerequisites(repo, builds, allow_install=False)
    assert dev.command(repo, builds, [operation, 'dev']) == 0
    assert calls.count('setup-webview') == 2
    assert receipt.read_bytes() == original[0]


@pytest.mark.parametrize('scenario', ['ready', 'approved', 'declined', 'noninteractive', 'xcode', 'broken'])
def test_dev_prerequisite_install_before_build(tmp_path, monkeypatch, scenario):
    from host.lifecycle import development as dev
    monkeypatch.setattr(dev, 'require_dev_java_consent', lambda *args, **kwargs: None)
    monkeypatch.setattr(dev, 'require_dev_webview', lambda *args, **kwargs: None)
    repo = tmp_path / 'CinterForgeTerminal'
    builds = tmp_path / 'Builds'
    for name in dev.REQUIRED:
        (tmp_path / name).mkdir()
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev.platform, 'machine', lambda: 'arm64')
    monkeypatch.setattr(dev.sys, 'stdin', SimpleNamespace(isatty=lambda: scenario != 'noninteractive'))
    installed = scenario == 'ready'
    calls = []
    monkeypatch.setattr(dev, 'mac_devtools_ready', lambda *args: installed)
    monkeypatch.setattr(dev, 'mac_vm_tools_ready', lambda *args: True)

    def run(cwd, *args, **kwargs):
        nonlocal installed
        calls.append(args)
        if scenario == 'declined':
            raise subprocess.CalledProcessError(1, args)
        installed = scenario != 'broken'

    monkeypatch.setattr(dev, 'run', run)
    if scenario in ('ready', 'approved'):
        dev.require_dev_prerequisites(repo, builds, allow_install=True)
        assert len(calls) == (scenario == 'approved')
    elif scenario == 'declined':
        with pytest.raises(subprocess.CalledProcessError):
            dev.require_dev_prerequisites(repo, builds, allow_install=True)
    else:
        with pytest.raises(RuntimeError, match='DevTools'):
            dev.require_dev_prerequisites(repo, builds, allow_install=scenario != 'xcode')
    assert calls == ([(repo / 'Cinter', 'install', 'devtools', 'mac')]
                     if scenario in ('approved', 'declined', 'broken') else [])


@pytest.mark.parametrize('scenario', ['ready', 'approved', 'declined', 'noninteractive', 'xcode', 'broken'])
def test_dev_vm_prerequisite_independent_install(tmp_path, monkeypatch, scenario):
    from host.lifecycle import development as dev
    monkeypatch.setattr(dev, 'require_dev_java_consent', lambda *args, **kwargs: None)
    monkeypatch.setattr(dev, 'require_dev_webview', lambda *args, **kwargs: None)
    repo = tmp_path / 'CinterForgeTerminal'
    builds = tmp_path / 'Builds'
    for name in dev.REQUIRED:
        (tmp_path / name).mkdir()
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev.platform, 'machine', lambda: 'arm64')
    monkeypatch.setattr(dev.sys, 'stdin', SimpleNamespace(isatty=lambda: scenario != 'noninteractive'))
    monkeypatch.setattr(dev, 'mac_devtools_ready', lambda *args: True)
    installed = scenario == 'ready'
    calls = []
    monkeypatch.setattr(dev, 'mac_vm_tools_ready', lambda *args: installed)

    def run(cwd, *args, **kwargs):
        nonlocal installed
        calls.append(args)
        if scenario == 'declined':
            raise subprocess.CalledProcessError(1, args)
        installed = scenario != 'broken'

    monkeypatch.setattr(dev, 'run', run)
    if scenario in ('ready', 'approved'):
        dev.require_dev_prerequisites(repo, builds, allow_install=True)
    elif scenario == 'declined':
        with pytest.raises(subprocess.CalledProcessError):
            dev.require_dev_prerequisites(repo, builds, allow_install=True)
    else:
        with pytest.raises(RuntimeError, match='Mac VM DevTools'):
            dev.require_dev_prerequisites(repo, builds, allow_install=scenario != 'xcode')
    assert calls == ([(repo / 'Cinter', 'install', 'devtools', 'vm-mac')]
                     if scenario in ('approved', 'declined', 'broken') else [])


@pytest.mark.parametrize('scenario', ['accept', 'decline', 'noninteractive', 'xcode'])
def test_dev_java_consent_owner_receipt_before_xcode(tmp_path, monkeypatch, scenario):
    from host.lifecycle import development as dev, craftmaster_dependency as cmdep
    monkeypatch.setattr(dev, 'require_dev_webview', lambda *args, **kwargs: None)
    source = REPO.parent / 'cinterforge-craftmaster'
    if not (source / 'lifecycle/minecraft_data.py').is_file():
        pytest.skip('CraftMaster sibling checkout required for owner consent integration')
    owner = load_module('java_consent_owner', source / 'data/CinterForgeJava.py')
    monkeypatch.setattr(cmdep, 'craftmaster_bedrock_module', lambda *args: owner)
    monkeypatch.setattr(cmdep, 'dependency_source', lambda *args: source)
    builds = tmp_path.resolve() / 'Builds'
    receipt = builds / 'Applications/CinterForgeCraftMaster/Server/Java/eula-acceptance.json'
    monkeypatch.setattr(dev.sys, 'stdin', SimpleNamespace(isatty=lambda: scenario != 'noninteractive'))
    prompts = []
    def answer(question):
        prompts.append(question)
        return 'accept' if scenario == 'accept' else 'decline'
    monkeypatch.setattr('builtins.input', answer)
    # Run the actual prerequisite gate; the two DevTools checks are unrelated.
    monkeypatch.setattr(dev, 'require_checkouts', lambda *args: None)
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev.platform, 'machine', lambda: 'arm64')
    monkeypatch.setattr(dev, 'mac_devtools_ready', lambda *args: True)
    monkeypatch.setattr(dev, 'mac_vm_tools_ready', lambda *args: True)
    repo = tmp_path / 'CinterForgeTerminal'
    if scenario == 'accept':
        dev.require_dev_prerequisites(repo, builds, allow_install=True)
        before = receipt.read_bytes()
        assert owner.provider(source / 'lifecycle', staged=False).java_eula_accepted(receipt.parent)
        # Xcode check-only and subsequent CLI builds reuse the same receipt.
        dev.require_dev_prerequisites(repo, builds, allow_install=False)
        dev.require_dev_prerequisites(repo, builds, allow_install=True)
        assert receipt.read_bytes() == before
        assert len(prompts) == 1
        # Invalid receipt cannot authorize a noninteractive build.
        receipt.write_text('{}')
        with pytest.raises(RuntimeError, match='EULA acceptance required'):
            dev.require_dev_prerequisites(repo, builds, allow_install=False)
        assert receipt.read_text() == '{}'
    else:
        with pytest.raises(RuntimeError, match='not accepted' if scenario == 'decline' else 'EULA acceptance required'):
            dev.require_dev_prerequisites(repo, builds, allow_install=scenario != 'xcode')
        assert not receipt.exists()
        assert len(prompts) == (scenario == 'decline')


def test_dev_vm_tools_require_real_executables_and_lima_entitlement(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    from host.mac import mac_bootstrap
    native = tmp_path / 'CinterForge'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    root = native / 'Toolchains/mac'
    paths = ('lima/bin/limactl', 'linuxkit/bin/linuxkit', 'qemu/bin/qemu-img',
             'qemu/bin/qemu-system-x86_64')
    for relative in paths:
        exe = root / relative
        exe.parent.mkdir(parents=True, exist_ok=True)
        exe.write_text('#!/bin/sh\necho fixture-version\n')
        exe.chmod(0o755)
    (root / 'qemu/share/qemu').mkdir(parents=True)
    monkeypatch.setattr(mac_bootstrap, '_lima_signature_state',
                        lambda path: (True, {'com.apple.security.virtualization': True}))
    assert dev.mac_vm_tools_ready(REPO, tmp_path / 'Builds')
    (root / paths[0]).chmod(0o644)
    assert not dev.mac_vm_tools_ready(REPO, tmp_path / 'Builds')
    (root / paths[0]).chmod(0o755)
    monkeypatch.setattr(mac_bootstrap, '_lima_signature_state', lambda path: (True, {}))
    assert not dev.mac_vm_tools_ready(REPO, tmp_path / 'Builds')


def test_dev_all_reports_missing_repos_before_any_work(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    repo = tmp_path / 'CinterForgeTerminal'
    repo.mkdir()
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev.platform, 'machine', lambda: 'arm64')
    monkeypatch.setattr(dev, 'run', lambda *args, **kwargs: pytest.fail('started work before preflight'))
    with pytest.raises(FileNotFoundError) as error:
        dev.command(repo, tmp_path / 'Builds', ['all', 'dev'])
    assert all(name in str(error.value) for name in dev.REQUIRED if name != repo.name)


@pytest.mark.parametrize('manifest', ['bootstrap', 'component', 'missing'])
def test_dev_mac_tools_manifest_and_executables(tmp_path, monkeypatch, manifest):
    from host.lifecycle import development as dev
    from host.mac.mac_bootstrap import SCHEMA
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeSettings import FOUR_SCHEMA
    native = tmp_path / 'CinterForge'
    builds = tmp_path / 'Builds'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    root = native / 'Toolchains/mac'
    binary = root / 'env/bin'
    binary.mkdir(parents=True)
    tools = {'cmake': 'cmake', 'ninja': 'ninja', 'python': 'python3', 'node': 'node',
             'colima': 'colima', 'docker': 'docker', 'buildx': 'docker-buildx'}
    for name in (*tools.values(), 'npm', 'npx'):
        exe = binary / name
        exe.write_text('#!/bin/sh\necho fixture-version\n')
        exe.chmod(0o755)
    if manifest == 'bootstrap':
        (root / 'bootstrap.json').write_text(json.dumps({'schema': SCHEMA,
            'tools': {key: str(binary / name) for key, name in tools.items()}}))
    elif manifest == 'component':
        receipt = builds / 'Applications/CinterForgeTerminal/DevTools/current/mac/stage-receipt.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'schema': FOUR_SCHEMA, 'target': 'devtools',
            'artifact': {'component': 'mac'}, 'files': {
                'DevTools/Builds/Toolchains/mac/env/bin/' + name: '0' * 64 for name in tools.values()}}))
    assert dev.mac_devtools_ready(REPO, builds) == (manifest != 'missing')
    (binary / 'ninja').chmod(0o644)
    assert not dev.mac_devtools_ready(REPO, builds)


@pytest.mark.parametrize('approved', [False, True])
def test_devtools_cli_explicit_consent(tmp_path, monkeypatch, approved):
    import runpy
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'CinterForge'))
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(tmp_path / 'Builds'))
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeDevTools as sdk
    driver = runpy.run_path(str(REPO / 'Cinter'))
    calls = []
    monkeypatch.setattr(sdk, '_install_devtools_components',
                        lambda builds, **kwargs: calls.append((builds, kwargs)) or 0)
    monkeypatch.setattr(driver['sys'], 'stdin', SimpleNamespace(isatty=lambda: False))
    args = ['install', 'devtools', 'mac']
    if approved:
        assert driver['main'](args + ['--yes']) == 0
        assert len(calls) == 1 and calls[0][1]['component'] == 'mac'
        assert calls[0][1]['confirm'] is False
    else:
        with pytest.raises(RuntimeError, match='requires confirmation'):
            driver['main'](args)
        assert not calls
        monkeypatch.setattr(driver['sys'], 'stdin', SimpleNamespace(isatty=lambda: True))
        assert driver['main'](args) == 0
        assert len(calls) == 1 and calls[0][1]['confirm'] is True


def test_devtools_declined_install_does_not_transfer_archive(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeDevTools as sdk
    monkeypatch.setattr(sdk, '_public_manifest', lambda *args, **kwargs: (
        {'component': 'mac', 'bytes': 1024}, 'fixture'))
    monkeypatch.setattr(sdk, '_download_public_devtools',
                        lambda *args, **kwargs: pytest.fail('download started without approval'))
    monkeypatch.setattr('builtins.input', lambda prompt: 'NO')
    builds = tmp_path / 'Builds'
    assert sdk._install_devtools_components(builds, component='mac') == 1
    assert not builds.exists()


def test_dev_content_uses_existing_setup_commands(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    commands = []
    monkeypatch.setattr(dev, 'run', lambda cwd, *args, **kwargs: commands.append(args))
    dev.content(tmp_path)
    assert commands == [(tmp_path / 'Cinter', 'setup', kind, 'internal')
                        for kind in ('stories', 'assets', 'content')]


def test_dev_receipts_detect_uncommitted_edit_deletion_and_output_damage(tmp_path):
    from host.lifecycle import development as dev
    source = tmp_path / 'source'
    source.mkdir()
    (source / 'script.py').write_text('first')
    output = tmp_path / 'product'
    calls = []
    def build():
        calls.append('build')
        output.write_text('product')
    def step():
        return dev.Receipts(tmp_path / 'receipts').phase('owner', [source], [output], build)
    assert step()
    assert not step()
    (source / '.DS_Store').write_text('debris')
    assert not step()
    (source / 'script.py').write_text('other')
    assert step()
    (source / 'extra.py').write_text('added')
    assert step()
    (source / 'extra.py').unlink()
    assert step()
    output.write_text('damaged')
    assert step()
    output.unlink()
    assert step()
    assert not step()
    assert len(calls) == 6


def test_dev_plugins_setup_rejects_incomplete_and_host_only_receipts(tmp_path):
    from host.lifecycle import development as dev
    report = tmp_path / 'setup.json'
    names = ['database-dependencies', 'assistant-source', 'template-source', 'acquisition',
             'assistant-rags', 'topic-rags', 'card-model']
    doc = {'schema': 'cinterforge.plugins.owner-cutover.v1', 'phase': 'setup', 'ok': True,
           'remaining': [], 'completed': [{'name': name, 'returncode': 0, 'runtime': 'host'} for name in names]}
    assert dev.plugins_setup_mismatches(report)
    report.write_text(json.dumps(doc))
    assert dev.plugins_setup_mismatches(report)
    for task in doc['completed'][1:-1]:
        task['runtime'] = 'Server CinterEnv'
    report.write_text(json.dumps(doc))
    assert not dev.plugins_setup_mismatches(report)
    doc['ok'] = False
    doc['completed'] = doc['completed'][:2]
    doc['remaining'] = names[2:]
    report.write_text(json.dumps(doc))
    assert dev.plugins_setup_mismatches(report)


def test_dev_pull_skips_dirty_and_fast_forwards_clean_checkout(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    def git(cwd, *args):
        return subprocess.check_output(['git', '-C', str(cwd), *args], stderr=subprocess.STDOUT)
    origin = tmp_path / 'origin'
    origin.mkdir()
    git(origin, 'init', '--initial-branch=main')
    git(origin, 'config', 'user.name', 'Test')
    git(origin, 'config', 'user.email', 'test@example.invalid')
    (origin / 'source.txt').write_text('first')
    git(origin, 'add', '.')
    git(origin, 'commit', '-m', 'first')
    workspace = tmp_path / 'workspace'
    workspace.mkdir()
    clean = workspace / 'CinterForgeServer'
    dirty = workspace / 'CinterForgeTerminal'
    untracked_branch = workspace / 'cinterforge-leveldb'
    later = workspace / 'CinterForgeCode'
    detached = workspace / 'CinterForgeVoxel'
    for checkout in (clean, dirty, untracked_branch, later, detached):
        git(workspace, 'clone', str(origin), str(checkout))
    git(untracked_branch, 'branch', '--unset-upstream')
    git(detached, 'checkout', '--detach')
    (dirty / 'local.txt').write_text('preserve')
    (origin / 'source.txt').write_text('second')
    git(origin, 'commit', '-am', 'second')
    dev.pull(workspace)
    assert (clean / 'source.txt').read_text() == 'second'
    assert (dirty / 'source.txt').read_text() == 'first'
    assert (dirty / 'local.txt').read_text() == 'preserve'
    assert not (workspace / 'CinterForgePlugins').exists()
    assert (untracked_branch / 'source.txt').read_text() == 'first'
    assert (detached / 'source.txt').read_text() == 'first'
    assert (later / 'source.txt').read_text() == 'second'


def test_dev_build_only_invokes_xcode(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    repo, builds = tmp_path / 'CinterForgeTerminal', tmp_path / 'Builds'
    binary = builds / dev.APP / 'Contents/MacOS/CinterForgeTerminal'
    commands = []
    monkeypatch.setattr(dev, 'require_dev_prerequisites', lambda *args, **kwargs: None)
    managed = tmp_path / 'managed/bin/python3'
    build_env = {'SSL_CERT_FILE': str(tmp_path / 'managed/ssl/cacert.pem')}
    monkeypatch.setattr(dev, 'managed_build_environment', lambda *_: (managed, build_env))
    def xcode(cwd, *args, **kwargs):
        assert kwargs['env'] == build_env
        commands.append(args)
        binary.parent.mkdir(parents=True)
        binary.write_text('fixture')
    monkeypatch.setattr(dev.platform, 'system', lambda: 'Darwin')
    monkeypatch.setattr(dev, 'run', xcode)
    staged = []
    monkeypatch.setattr(dev, 'stage_development_app', lambda *args: staged.append(args))
    assert dev.command(repo, builds, ['build', 'dev']) == 0
    assert staged == [(builds, builds / dev.APP)]
    assert len(commands) == 1
    assert commands[0][0] == '/usr/bin/xcodebuild'
    assert commands[0][-1] == 'build'
    assert 'CINTER_DEV_PYTHON=' + str(managed) in commands[0]


@pytest.mark.parametrize('mode', ['relocated', 'explicit', 'missing'])
def test_dev_managed_python_and_tls_bundle(tmp_path, monkeypatch, mode):
    from host.lifecycle import development as dev
    native = tmp_path / 'Application Support/CinterForge'
    prefix = native / 'Toolchains/mac/env'
    python = prefix / 'bin/python3'
    python.parent.mkdir(parents=True)
    python.touch()
    python.chmod(0o755)
    ca = prefix / 'ssl/cacert.pem'
    if mode == 'explicit':
        ca = tmp_path / 'private-ca.pem'
    if mode != 'missing':
        ca.parent.mkdir(parents=True, exist_ok=True)
        ca.write_text('fixture CA')
    parent = {'PATH': '/personal/bin:/usr/bin', 'PYTHONHOME': '/personal',
              'PYTHONPATH': '/personal/lib', 'VIRTUAL_ENV': '/personal/venv'}
    if mode == 'explicit':
        parent['SSL_CERT_FILE'] = str(ca)
    probes = []
    def probe(args, *, env, check):
        assert args[:3] == [str(python), '-I', '-B']
        assert check and env['SSL_CERT_FILE'] == str(ca)
        assert env['PATH'].split(os.pathsep)[0] == str(python.parent)
        assert not {'PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'} & env.keys()
        probes.append(args)
    monkeypatch.setattr(dev.subprocess, 'run', probe)
    if mode == 'missing':
        with pytest.raises(RuntimeError, match='CA bundle is missing'):
            dev.managed_build_environment(native, parent)
        assert not probes
    else:
        executable, env = dev.managed_build_environment(native, parent)
        assert executable == python and env['SSL_CERT_FILE'] == str(ca)
        assert env.get('CINTERFORGE_MANAGED_CA_FILE') == (str(ca) if mode == 'relocated' else None)
        assert len(probes) == 1
    assert parent['PYTHONHOME'] == '/personal'


def test_dev_native_owner_environment_isolates_xcode_search_paths(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    sdk = tmp_path / 'Xcode.app/SDKs/MacOSX27.0.sdk'
    (sdk / 'usr/lib').mkdir(parents=True)
    (sdk / 'usr/lib/libc++.tbd').touch()
    parent = {'SDKROOT': '/wrong/sdk', 'CPATH': '/wrong/include',
              'CPLUS_INCLUDE_PATH': '/wrong/cxx', 'CXXFLAGS': '-I/wrong',
              'DEVELOPER_DIR': '/Applications/Xcode.app/Contents/Developer',
              'PATH': '/tools:/usr/bin', 'CINTER_BUILDS_ROOT': '/Builds'}
    def xcrun(args, *, env, text):
        assert args == ['/usr/bin/xcrun', '--sdk', 'macosx', '--show-sdk-path']
        assert 'SDKROOT' not in env and 'CPATH' not in env
        assert env['DEVELOPER_DIR'] == parent['DEVELOPER_DIR']
        return str(sdk) + '\n'
    monkeypatch.setattr(dev.subprocess, 'check_output', xcrun)
    result = dev.native_owner_environment(parent)
    assert result['SDKROOT'] == str(sdk)
    assert result['PATH'] == parent['PATH']
    assert result['CINTER_BUILDS_ROOT'] == parent['CINTER_BUILDS_ROOT']
    assert 'CPLUS_INCLUDE_PATH' not in result and 'CXXFLAGS' not in result
    assert parent['SDKROOT'] == '/wrong/sdk'



@pytest.mark.parametrize('scenario', ['migrate', 'already-consented', 'no-consent', 'declined', 'bad-archive'])
def test_dev_java_stages_only_existing_consented_runtime(tmp_path, monkeypatch, scenario):
    """Exercise real owner receipt, pinned archive extraction and launch paths offline."""
    import tarfile
    from host.lifecycle import craftmaster_dependency as dep
    source = REPO.parent / 'cinterforge-craftmaster'
    if not (source / 'data/CinterForgeJava.py').is_file():
        pytest.skip('CraftMaster sibling checkout required')
    owner = load_module('java_native_stage_owner', source / 'data/CinterForgeJava.py')
    cm = owner.provider(source / 'lifecycle', staged=False)
    builds = tmp_path / 'Builds'
    native = tmp_path / 'CinterForge'
    root = native / 'Servers/Java'
    owner_root = builds / 'Applications/CinterForgeCraftMaster/Server/Java'
    stage_data = builds / 'Applications/CinterForgeCraftMaster/Stage/mac/data'
    shared = native / 'Toolchains/Java/mac/aarch64' / owner.VERSION
    shared.mkdir(parents=True)
    filename = owner.archive_name('mac', 'aarch64')
    archive = shared / filename
    # A real tar extraction and real subprocess version probe, not a JVM.
    java_fixture = tmp_path / 'java'
    java_fixture.write_text('#!/bin/sh\necho \'openjdk version "25.0.5.1"\'\necho "25.0.5.1+2"\n')
    java_fixture.chmod(0o755)
    with tarfile.open(archive, 'w:gz') as tar:
        tar.add(java_fixture, arcname='jdk/Contents/Home/bin/java')
    pin = cm.digest(archive)
    monkeypatch.setattr(cm, 'MAC_JDK_PINS', {'arm64': ('aarch64', pin)})
    monkeypatch.setattr(cm, 'mac_jdk_paths', lambda _: (shared, filename, pin))
    monkeypatch.setattr(owner, 'native_target', lambda: ('mac', 'aarch64'))
    def provider(path, *, staged=True):
        assert path == stage_data and staged
        return cm
    monkeypatch.setattr(owner, 'provider', provider)
    monkeypatch.setattr(dep, 'craftmaster_bedrock_module', lambda *args: owner)
    monkeypatch.setattr(dep, 'application_root', lambda: native)
    def no_network(*args, **kwargs):
        pytest.fail('Native Java stage must not download or resolve remote metadata')
    monkeypatch.setattr(cm, '_download', no_network)
    monkeypatch.setattr(owner, '_asset', no_network)
    if scenario != 'no-consent':
        cm.require_java_eula(owner_root, interactive=True, input_fn=lambda _: 'accept')
    jar = owner_root / f'minecraft_server_{cm.JAVA_VERSION}.jar'
    jar.parent.mkdir(parents=True, exist_ok=True)
    jar.write_bytes(b'fixture jar')
    monkeypatch.setattr(cm, 'SERVER_SHA1', cm.digest(jar, 'sha1'))
    receipt = root / 'eula-acceptance.json'
    if scenario == 'already-consented':
        cm.require_java_eula(root, interactive=True, input_fn=lambda _: 'accept')
    elif scenario == 'declined':
        cm.json_write(receipt, {'accepted': False})
    original = receipt.read_bytes() if receipt.is_file() else None
    if scenario == 'bad-archive':
        archive.write_bytes(b'corrupt')
        with pytest.raises(RuntimeError, match='SHA-256 mismatch'):
            dep.stage_developer_java(builds)
        assert not (root / jar.name).exists()
        assert not (root / 'JDK/mac/aarch64' / owner.VERSION / 'Runtime').exists()
        return
    dep.stage_developer_java(builds)
    if scenario in ('no-consent', 'declined'):
        assert not (root / 'JDK').exists()
        assert not (root / jar.name).exists()
        assert (receipt.read_bytes() if receipt.is_file() else None) == original
        return
    assert cm.java_eula_accepted(root)
    if original is None:
        assert cm.json_read(receipt) == cm.json_read(owner_root / receipt.name)
    else:
        assert receipt.read_bytes() == original
    java, installed_jar = owner.launch_runtime(root, cm, target='mac', arch='aarch64')
    assert java.is_file() and java.is_relative_to(root)
    assert installed_jar.read_bytes() == jar.read_bytes()
    assert owner.java_status(root, stage_data)['installed'] is True
    snapshot = {path: (path.stat().st_mtime_ns, cm.digest(path))
                for path in root.rglob('*') if path.is_file()}
    dep.stage_developer_java(builds)
    assert {path: (path.stat().st_mtime_ns, cm.digest(path)) for path in snapshot} == snapshot


def test_dev_database_setup_uses_selected_plugins_interpreter(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    interpreter = tmp_path / 'Toolchains/mac/env/bin/python3'
    interpreter.parent.mkdir(parents=True)
    interpreter.touch()
    converter = tmp_path / 'CinterForgeConverter'
    env = {'PYTHON': str(interpreter)}
    calls = []
    monkeypatch.setattr(dev, 'run', lambda cwd, *args, **kwargs: calls.append((cwd, args, kwargs)))
    dev.prepare_plugin_python(converter, interpreter, env)
    assert calls == [(converter, (interpreter, '-B', converter / 'build.py', 'setup-databases'), {'env': env})]
    interpreter.unlink()
    with pytest.raises(RuntimeError, match='Missing Plugins producer Python'):
        dev.prepare_plugin_python(converter, interpreter, env)


def test_dev_application_stage_reuses_healthy_install_and_repairs_damage(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    from host import HOST_RELEASE
    import plistlib
    import shutil
    builds = tmp_path / 'Builds'
    source = builds / dev.APP
    binary = source / 'Contents/MacOS/CinterForgeTerminal'
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b'executable')
    marker = source / 'Contents/Resources/DeveloperBuilds.txt'
    marker.parent.mkdir()
    marker.write_text(str(builds) + '\n')
    (source / 'Contents/Info.plist').write_bytes(plistlib.dumps({
        'CFBundleVersion': HOST_RELEASE, 'CFBundleExecutable': 'CinterForgeTerminal'}))
    native = tmp_path / 'CinterForge'
    copies = []
    monkeypatch.setattr(dev.subprocess, 'run', lambda *args, **kwargs: None)
    def ditto(cwd, executable, src, dst):
        assert executable == '/usr/bin/ditto'
        assert dst.parent.parent == builds / dev.DEV / 'Installation/Transactions'
        assert not dst.is_relative_to(native)
        copies.append(dst)
        shutil.copytree(src, dst)
    monkeypatch.setattr(dev, 'run', ditto)
    destination = dev.stage_development_app(builds, source, native)
    assert destination == dev.installed_dev_app(native)
    (destination.parent / 'stage-receipt.json').write_text('obsolete release')
    dev.stage_development_app(builds, source, native)
    assert len(copies) == 1
    assert not (destination.parent / 'stage-receipt.json').exists()
    installed_binary = destination / 'Contents/MacOS/CinterForgeTerminal'
    installed_binary.write_bytes(b'damaged')
    dev.stage_development_app(builds, source, native)
    assert len(copies) == 2
    assert installed_binary.read_bytes() == b'executable'
    assert not list((builds / dev.DEV / 'Installation/Transactions').iterdir())
    assert not list(destination.parent.glob('dev-stage-*'))
    marker.write_text('/wrong/Builds\n')
    with pytest.raises(RuntimeError, match='wrong Builds location'):
        dev.stage_development_app(builds, source, native)
    assert installed_binary.read_bytes() == b'executable'


@pytest.mark.parametrize('failure', ['populate', 'rename', 'restore'])
@pytest.mark.parametrize('preserve_name', [False, True])
def test_dev_tree_stage_preserves_previous_on_failure(tmp_path, monkeypatch, failure, preserve_name):
    from host.lifecycle import development as dev
    destination = tmp_path / 'Installed/App.app'
    destination.mkdir(parents=True)
    (destination / 'payload').write_text('previous')
    scratch = tmp_path / 'Builds/Intermediates/Transactions'
    original_rename = Path.rename

    def populate(candidate):
        candidate.mkdir()
        (candidate / 'payload').write_text('new')
        if failure == 'populate':
            raise OSError('candidate verification failed')

    def rename(path, target):
        if path.name == 'Candidate' or (preserve_name and path.parent.name == 'Candidate') or (failure == 'restore' and path.name == 'Previous'):
            raise OSError('simulated rename failure')
        return original_rename(path, target)

    monkeypatch.setattr(Path, 'rename', rename)
    with pytest.raises(OSError) as caught:
        dev.replace_tree(destination, populate, scratch=scratch, preserve_name=preserve_name)
    if failure == 'restore':
        retained = list(scratch.glob('dev-stage-*/Previous/payload'))
        assert len(retained) == 1 and retained[0].read_text() == 'previous'
        assert 'Previous installation retained' in ' '.join(caught.value.__notes__)
    else:
        assert (destination / 'payload').read_text() == 'previous'
        assert not list(scratch.iterdir())
    assert not list(destination.parent.glob('dev-stage-*'))


def test_mac_release_candidates_preserve_previous_bundle_on_failure(tmp_path, monkeypatch):
    from host.mac import mac_app
    from host.python import manager
    from host.lifecycle import universal_package as package
    builds = tmp_path / 'Builds'
    host = builds / 'Python/Host/mac/arm64' / mac_app.HOST_RELEASE
    binary = host / 'bin/CinterForgeTerminal'
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b'\xcf\xfa\xed\xfe')
    python = builds / 'Python/Environments/mac/arm64/cinterterminalenv/bin/python'
    python.parent.mkdir(parents=True)
    python.write_bytes(b'fixture')
    app = mac_app.application(builds)
    app.mkdir(parents=True)
    (app / 'previous').write_text('previous app')
    monkeypatch.setattr(manager, '_verify_host_stage', lambda *a, **k: {'features': {'application_shell': True}})
    monkeypatch.setattr(mac_app, 'build_icns', lambda icon, destination, builds: destination.write_bytes(b'fixture icon'))
    def fail_resources(builds, candidate):
        assert candidate.name == app.name and candidate != app
        (candidate / 'Contents/Resources/new-site').write_text('candidate')
        raise RuntimeError('CardService staging failed')
    monkeypatch.setattr(mac_app, '_stage_complete_resources', fail_resources)
    with pytest.raises(RuntimeError, match='CardService staging failed'):
        mac_app.stage(builds)
    assert (app / 'previous').read_text() == 'previous app'
    assert not (app / 'Contents').exists()
    signed = builds / 'Prepared/MacSigned'
    previous = signed / 'MacSignedRelease' / app.name
    previous.mkdir(parents=True)
    (previous / 'previous').write_text('signed app')
    def fail_sign(candidate):
        assert candidate.name == app.name and candidate != previous
        raise RuntimeError('signing failed')
    monkeypatch.setattr(mac_app, '_sign_and_verify', fail_sign)
    with pytest.raises(RuntimeError, match='signing failed'):
        package._signed_mac_zip_assets({app.name + '/Contents/Info.plist': b'fixture'}, signed, notarize=False)
    assert (previous / 'previous').read_text() == 'signed app'


@pytest.mark.parametrize('connect_result', [0, 61])
def test_mac_native_ui_port_preflight(monkeypatch, connect_result):
    from host.mac import mac_app
    from unittest.mock import MagicMock
    probe = MagicMock()
    probe.__enter__.return_value = probe
    probe.connect_ex.return_value = connect_result
    monkeypatch.setattr(mac_app.socket, 'socket', lambda *args: probe)
    if connect_result == 0:
        with pytest.raises(RuntimeError, match='free port 20300'):
            mac_app.require_native_ui_port_free()
    else:
        mac_app.require_native_ui_port_free()
    probe.settimeout.assert_called_once_with(0.5)
    probe.connect_ex.assert_called_once_with(('127.0.0.1', 20300))
    probe.__exit__.assert_called_once()


@pytest.mark.parametrize('args', [
    ['all', 'all', 'publish', 'beta'], ['all', 'mac'],
    ['test', 'mac'], ['test', 'all'],
])
def test_mac_lifecycle_preflight_before_expensive_phases(monkeypatch, args):
    import runpy
    from host.mac import mac_app
    driver = runpy.run_path(str(REPO / 'Cinter'))
    monkeypatch.setattr(driver['platform'], 'system', lambda: 'Darwin')
    def blocked():
        raise RuntimeError('Real staged app Test requires free port 20300')
    monkeypatch.setattr(mac_app, 'require_native_ui_port_free', blocked)
    monkeypatch.setitem(driver['main'].__globals__, 'invoke',
                        lambda *args: pytest.fail('expensive lifecycle phase started'))
    with pytest.raises(RuntimeError, match='free port 20300'):
        driver['main'](args)


def test_mac_lifecycle_preflight_free_continues(monkeypatch):
    import runpy
    from host.mac import mac_app
    driver = runpy.run_path(str(REPO / 'Cinter'))
    monkeypatch.setattr(driver['platform'], 'system', lambda: 'Darwin')
    calls = []
    monkeypatch.setattr(mac_app, 'require_native_ui_port_free', lambda: calls.append('preflight'))
    monkeypatch.setitem(driver['main'].__globals__, 'invoke',
                        lambda *args: calls.append(args[-2:]))
    assert driver['main'](['all', 'mac']) == 0
    assert calls == ['preflight', ('setup', 'mac'), ('build', 'mac'),
                     ('stage', 'mac'), ('test', 'mac')]
    calls.clear()
    assert driver['main'](['all', 'win']) == 0
    assert calls == [('setup', 'win'), ('build', 'win'), ('stage', 'win'), ('test', 'win')]


@pytest.mark.parametrize('failures, diagnostic, timestamp, attempts, succeeds', [
    (1, 'A timestamp was expected but was not found.', True, 2, True),
    (3, 'The timestamp service is not available.', True, 4, True),
    (4, 'A timestamp was expected but was not found.', True, 4, False),
    (1, 'errSecInternalComponent', True, 1, False),
    (1, 'A timestamp was expected but was not found.', False, 1, False),
])
def test_mac_codesign_timestamp_retry(monkeypatch, capsys, failures, diagnostic,
                                      timestamp, attempts, succeeds):
    from host.mac import mac_app
    flags = ['--options', 'runtime', '--timestamp'] if timestamp else ['--timestamp=none']
    arguments = ['--force', '--sign', 'identity', '--preserve-metadata=entitlements',
                 *flags, '/fixture/library.dylib']
    expected = ['/usr/bin/codesign', *arguments]
    calls, sleeps = [], []

    def run(command, **kwargs):
        assert kwargs == {'capture_output': True, 'text': True}
        calls.append(list(command))
        failure = len(calls) <= failures
        return subprocess.CompletedProcess(command, int(failure), '', diagnostic if failure else '')

    monkeypatch.setattr(mac_app.subprocess, 'run', run)
    monkeypatch.setattr(mac_app.time, 'sleep', sleeps.append)
    if succeeds:
        mac_app._codesign(arguments)
    else:
        with pytest.raises(subprocess.CalledProcessError) as caught:
            mac_app._codesign(arguments)
        assert caught.value.stderr == diagnostic
        assert caught.value.cmd == expected
    assert calls == [expected] * attempts
    assert sleeps == [2, 5, 10][:attempts - 1]
    assert diagnostic in capsys.readouterr().out


def test_dev_finalize_seals_changed_bundle_before_install(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    from host.mac import mac_app
    from host import HOST_RELEASE
    import plistlib
    import subprocess

    builds = tmp_path / 'Builds'
    source = builds / dev.APP
    binary = source / 'Contents/MacOS/CinterForgeTerminal'
    binary.parent.mkdir(parents=True)
    binary.write_bytes(b'owner executable')
    resources = source / 'Contents/Resources'
    resources.mkdir()
    (resources / 'DeveloperBuilds.txt').write_text(str(builds) + '\n')
    (source / 'Contents/Info.plist').write_bytes(plistlib.dumps({
        'CFBundleVersion': HOST_RELEASE, 'CFBundleExecutable': 'CinterForgeTerminal'}))
    seal = source / 'Contents/_CodeSignature/CodeResources'
    events = []

    def sign(args):
        assert args[:5] == ['--force', '--sign', '-', '--timestamp=none', '--entitlements']
        assert Path(args[5]).name == 'Debug.entitlements'
        assert Path(args[6]) == source
        events.append('sign')
        seal.parent.mkdir(exist_ok=True)
        seal.write_text(dev.sha(binary))

    def verify(app):
        assert app == source
        events.append('verify')
        assert seal.read_text() == dev.sha(binary)

    def stage(builds_arg, source_arg, native_root=None):
        assert (builds_arg, source_arg) == (builds, source)
        assert events[-1] == 'verify'
        events.append('stage')
        return source

    monkeypatch.setattr(mac_app, '_codesign', sign)
    monkeypatch.setattr(mac_app, '_verify_signature', verify)
    monkeypatch.setattr(dev, 'stage_development_app', stage)
    # Initial build seals the app before it is eligible for staging.
    assert dev.finalize_development_app(builds, source) == source
    assert events == ['sign', 'verify', 'stage']
    events.clear()
    dev.finalize_development_app(builds, source)
    assert events == ['verify', 'stage']
    # Owner script replaces the executable, but Xcode may leave an old seal.
    events.clear()
    binary.write_bytes(b'changed owner executable')
    dev.finalize_development_app(builds, source)
    assert events == ['sign', 'verify', 'stage']
    # Failed signing must stop before touching the installed application.
    binary.write_bytes(b'new owner executable')
    events.clear()
    def fail(args):
        events.append('sign failed')
        raise subprocess.CalledProcessError(1, args)
    monkeypatch.setattr(mac_app, '_codesign', fail)
    with pytest.raises(subprocess.CalledProcessError):
        dev.finalize_development_app(builds, source)
    assert events == ['sign failed']
    assert 'Signed development app' not in dev.Receipts(builds / dev.DEV / 'Signing').phases


def test_debug_browser_starts_same_service_and_stops_on_interrupt(tmp_path, monkeypatch):
    from webapp.runtime import CinterForgeService as service
    builds = tmp_path / 'Builds'
    builds.mkdir()
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'developer')
    calls = []
    signal_handlers = {}
    monkeypatch.setattr(service.signal, 'signal', lambda sig, handler: signal_handlers.update({sig: handler}))
    def handle(method, params):
        calls.append((method, params))
        if method == 'start':
            return {'url': 'http://127.0.0.1:20300/', 'native_grant': 'private+grant'}
        return {'stopped': True}
    def launch(args, **kwargs):
        assert args == ['/usr/bin/open', 'http://127.0.0.1:20300/_native_open?key=private%2Bgrant']
        signal_handlers[service.signal.SIGINT](None, None)
        return SimpleNamespace(returncode=0)
    monkeypatch.setattr(service, 'handle', handle)
    monkeypatch.setattr(service.subprocess, 'run', launch)
    assert service.debug_browser_main(['--builds', str(builds)]) == 0
    assert calls == [('start', {'builds': str(builds), 'browser_debug': True}), ('stop', {})]


def test_debug_browser_requires_private_session(tmp_path, monkeypatch):
    import sys
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
    from runtime.CinterForgeWebSockets import _is_authorized, _viewer_authorized, TERMINAL_PORT
    owner = SimpleNamespace(browser_debug=True, lan=False, lan_login=None,
                            server_port=20300, native_cookie='private-cookie', cli_token='private-cli')
    class Request(CinterForgeHTTPAuthorization):
        server = owner
        client_address = ('127.0.0.1', 0)
        headers = {'Host': '127.0.0.1:20300'}
        def _native_if_display(self):
            return self.headers.get('Cookie') == 'cinter_native=private-cookie'
    request = Request()
    assert not request._lan_logged_in()
    request.headers['Cookie'] = 'cinter_native=private-cookie'
    assert request._lan_logged_in()
    request.headers['Origin'] = 'https://foreign.example'
    assert not request._lan_logged_in()
    request.headers = {'Host': '127.0.0.1:20300', 'X-Cinter-CLI-Token': 'private-cli'}
    assert request._lan_logged_in()
    request.headers['Host'] = 'foreign.example:20300'
    assert not request._lan_logged_in()
    headers = {'host': '127.0.0.1:20303', 'origin': 'http://127.0.0.1:20300'}
    assert not _is_authorized(owner, headers, '127.0.0.1', TERMINAL_PORT)
    headers['cookie'] = 'cinter_native=private-cookie'
    assert _is_authorized(owner, headers, '127.0.0.1', TERMINAL_PORT)
    assert not _is_authorized(owner, headers, '192.168.1.2', TERMINAL_PORT)
    assert not _viewer_authorized(owner, {}, '127.0.0.1')
    assert _viewer_authorized(owner, {'Cookie': 'cinter_native=private-cookie'}, '127.0.0.1')


@pytest.mark.parametrize('scenario,expected', [
    ('valid', 200), ('production', 403), ('no_cookie', 403),
    ('no_token', 403), ('no_origin', 403), ('foreign_origin', 403),
    ('remote_peer', 403), ('wrong_type', 400), ('oversize', 400),
    ('invalid_event', 400), ('rate_limit', 429),
])
def test_browser_diagnostic_authorization(monkeypatch, scenario, expected):
    import threading
    import time
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
    from runtime.CinterForgeHTTPRoutes import CinterForgeHTTPRoutes
    events = []
    owner = SimpleNamespace(browser_debug=scenario != 'production', lan=False,
        server_port=20300, origin='http://127.0.0.1:20300', native_cookie='native-cookie',
        token='api-token', cli_token='cli-token', log_event=events.append,
        browser_log_lock=threading.Lock(), browser_log_window=time.monotonic(),
        browser_log_count=240 if scenario == 'rate_limit' else 0)
    class Request(CinterForgeHTTPRoutes, CinterForgeHTTPAuthorization):
        server = owner
        client_address = ('192.168.1.2' if scenario == 'remote_peer' else '127.0.0.1', 0)
        def _json(self, status, body):
            self.response = (status, body)
    request = Request()
    event = {'level': 'error', 'kind': 'exception', 'message': 'safe test exception', 'sequence': 1}
    if scenario == 'invalid_event':
        event['sequence'] = True
    raw = json.dumps(event).encode()
    request.rfile = io.BytesIO(raw)
    request.headers = {'Host': '127.0.0.1:20300', 'Origin': owner.origin,
        'Cookie': 'cinter_native=native-cookie', 'X-CPH-Token': owner.token,
        'Content-Type': 'application/json', 'Content-Length': str(len(raw))}
    for case, header in [('no_cookie', 'Cookie'), ('no_token', 'X-CPH-Token'), ('no_origin', 'Origin')]:
        if scenario == case:
            del request.headers[header]
    if scenario == 'foreign_origin':
        request.headers['Origin'] = 'https://foreign.example'
    if scenario == 'wrong_type':
        request.headers['Content-Type'] = 'text/plain'
    if scenario == 'oversize':
        request.headers['Content-Length'] = '8193'
    request._browser_debug_log()
    assert request.response[0] == expected
    assert sum('safe test exception' in line for line in events) == (1 if expected == 200 else 0)


def test_debug_log_redacts_and_mirrors(monkeypatch, tmp_path, capsys):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeHTTP import CinterForgeHTTPServer
    from runtime.CinterForgeLogging import CinterForgeRuntimeLog
    log = CinterForgeRuntimeLog(tmp_path)
    owner = SimpleNamespace(browser_debug=True, token='private-value', native_cookie='native-cookie',
        native_grant='grant-value', cli_token='cli-value', lan_cookie='lan-value', log=log)
    try:
        CinterForgeHTTPServer.log_event(owner, 'failed http://127.0.0.1/a?key=hidden data:abc private-value')
        CinterForgeHTTPServer.log_event(owner, 'password=do-not-print')
        console = capsys.readouterr().out
        disk = log.path.read_text()
        for output in (console, disk):
            assert 'failed http://127.0.0.1/a?[query omitted]' in output
            assert '[data/blob URL omitted]' in output
            assert '[sensitive diagnostic omitted]' in output
            for secret in ('hidden', 'data:abc', 'private-value', 'do-not-print'):
                assert secret not in output
        owner.browser_debug = False
        CinterForgeHTTPServer.log_event(owner, 'installed log')
        assert capsys.readouterr().out == ''
        assert 'installed log' in log.path.read_text()
    finally:
        log.close()


@pytest.mark.parametrize('method,route', [
    ('POST', '/api/v1/virtual-folders'),
    ('POST', '/api/v1/virtual-folders/favorites/cards'),
    ('POST', '/api/v1/virtual-folders/favorites/metadata'),
    ('DELETE', '/api/v1/virtual-folders/favorites'),
])
def test_native_virtual_folder_mutations(method, route):
    handler = Handler(route, origin='http://127.0.0.1:20300')
    assert DESKTOP.proxy_card_service(handler, method)
    assert handler.calls == [(method, route)]
    for options in ({'native': False}, {'origin': 'http://127.0.0.1:20330'}, {}):
        handler = Handler(route, **options)
        assert DESKTOP.proxy_card_service(handler, method)
        assert handler.response[0] == 403 and not handler.calls


def test_native_collection_absolute_paths(tmp_path, monkeypatch):
    import sys
    from urllib.parse import urlencode
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path))
    for relative in ('Cards/Pete/Card.jpg', 'Catalog/Packs/PACK-CINTER.jpg'):
        handler = Handler('/cinter/file?' + urlencode({'path': str(tmp_path / relative)}))
        assert DESKTOP.proxy_card_service(handler, 'GET')
        assert handler.calls == [('GET', '/cinter/file?' + urlencode({'ref': relative}))]
    for relative in ('Models/secret.gguf', 'Cards/secret.txt', 'Catalog/private.json'):
        handler = Handler('/cinter/file?' + urlencode({'path': str(tmp_path / relative)}))
        assert DESKTOP.proxy_card_service(handler, 'GET')
        assert handler.response[0] == 403 and not handler.calls


def test_native_virtual_folder_storage_uses_persistent_root(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO.parent / 'CinterForgeServer'))
    from cf.io.CinterVirtualFolders import save_virtual_folder, list_virtual_folders, get_virtual_folder, delete_virtual_folder
    monkeypatch.setenv('CINTERFORGE_DESKTOP_USER_DATA_ROOT', str(tmp_path))
    save_virtual_folder('favorites', {'name': 'Favorites', 'cards': []})
    assert (tmp_path / 'Collections/favorites.json').is_file()
    assert list_virtual_folders() == ['favorites']
    assert get_virtual_folder('favorites')['name'] == 'Favorites'
    assert delete_virtual_folder('favorites')
    assert list_virtual_folders() == []



def test_native_collection_asset_owner(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO.parent / 'CinterForgeServer'))
    from cf.io.CinterIO import native_collection_asset_path
    native = tmp_path / 'native'
    native.mkdir()
    relative = 'Catalog/Packs/PACK-CINTER.jpg'
    card = native / relative
    card.parent.mkdir(parents=True)
    card.write_bytes(b'actual card bytes')
    assert native_collection_asset_path(native, relative).read_bytes() == b'actual card bytes'
    assert native_collection_asset_path(native, 'Cards/missing.jpg') is None
    assert native_collection_asset_path(native, 'Catalog/../private') is None
    outside = tmp_path / 'private.jpg'
    outside.write_bytes(b'private')
    (card.parent / 'linked.jpg').symlink_to(outside)
    assert native_collection_asset_path(native, 'Catalog/Packs/linked.jpg') is None


@pytest.mark.parametrize("receipt_engine", [False, True])
def test_development_converter_real_owner_http(tmp_path, monkeypatch, receipt_engine):
    """Real staged Python HTTP service; a synthetic CLI verifies transport only."""
    import shutil
    import threading
    import urllib.request
    import urllib.error
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    converter = REPO.parent / 'CinterForgeConverter'
    builds = tmp_path / 'Builds'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path / 'Native'))
    monkeypatch.delenv('CFCONVERTER_SEARCH_DB', raising=False)
    product = builds / 'CreativeSuite/Built/cfconverter/web/2026'
    (product / 'frontend').mkdir(parents=True)
    (product / 'frontend/index.html').write_text('fixture')
    for name in ('ConverterLocalServer.py', 'ConverterAPI.py'):
        shutil.copy2(converter / name, product / name)
    (product / 'api').mkdir()
    for name in ('__init__.py', 'suite_formats.py'):
        shutil.copy2(converter / 'api' / name, product / 'api' / name)
    executable = builds / 'CreativeSuite/Built/cfconverter/mac/2026/Output/Converter'
    executable.parent.mkdir(parents=True)
    assimp = (tmp_path / 'external-sdk/bin/assimp' if receipt_engine
              else executable.parent / 'Engines/assimp')
    assimp.parent.mkdir(parents=True)
    assimp.write_text('#!/bin/sh\ncase "$1" in\n listext) echo "*.obj;*.fbx";;\n listexport) echo obj;;\n exportinfo) printf "obj\\nWavefront OBJ\\nFile extension: obj\\n";;\n *) exit 1;;\nesac\n')
    assimp.chmod(0o755)
    monkeypatch.delenv('CFCONVERTER_ASSIMP', raising=False)
    if receipt_engine:
        import hashlib
        receipt = builds / 'CreativeSuite/SDKs/cfconverter/mac/manifest.json'
        receipt.parent.mkdir(parents=True)
        receipt.write_text(json.dumps({'schema': 'cinterforge.cfconverter.engines.v1',
            'platform': 'mac', 'engines': {'assimp': {'path': str(assimp),
                'sha256': hashlib.sha256(assimp.read_bytes()).hexdigest(), 'packaged': False}}}))
        monkeypatch.setenv('PATH', '/usr/bin:/bin')
        # A stale receipt must be rejected, not silently treated as zero formats.
        original = assimp.read_bytes()
        assimp.write_bytes(original + b'\n# changed')
        with pytest.raises(RuntimeError, match='assimp hash mismatch'):
            DESKTOP.developer_converter_engine_environment(builds, {})
        assimp.write_bytes(original)
    executable.write_text('#!/bin/sh\necho \'{"formats":[],"counts":{},"errors":{}}\'\n')
    executable.chmod(0o755)
    owner = SimpleNamespace(builds=builds, browser_debug=True, server_port=20300,
        converter_service_lock=threading.Lock(), converter_service=None,
        converter_service_error=None, _stopping=False, log_event=lambda _: None)
    class Request:
        server = owner
        headers = {'Host': '127.0.0.1:20300'}
        authenticated = True
        def _native_if_display(self):
            return self.authenticated
        def _json(self, code, body):
            self.response = code, body
        def _send(self, code, body, content_type):
            assert content_type.startswith('application/json')
            self.response = code, json.loads(body)
    # An actual read-only FTS index, isolated from the developer's real data.
    import sqlite3
    database = builds / 'Databases/ConverterSearch/converter_search.db'
    database.parent.mkdir(parents=True)
    with sqlite3.connect(database) as db:
        db.executescript("""
            CREATE TABLE meta(key TEXT, value TEXT);
            INSERT INTO meta VALUES('schema','cinterforge.cfconverter.search.v1'),('complete','1');
            CREATE TABLE providers(id INTEGER PRIMARY KEY,name TEXT,count INTEGER);
            INSERT INTO providers VALUES(1,'pd12m',1);
            CREATE TABLE url_bases(id INTEGER PRIMARY KEY,prefix TEXT);
            CREATE TABLE assets(rowid INTEGER PRIMARY KEY,provider INTEGER,asset_id TEXT,title TEXT,description TEXT,mime_type TEXT,license TEXT,creator TEXT,source_base INTEGER,source_tail TEXT,thumb_base INTEGER,thumb_tail TEXT,kind TEXT,category TEXT);
            INSERT INTO assets VALUES(1,1,'blue-one','Blue mountain','Fixture','image/jpeg','CC0','Artist',NULL,'',NULL,'','image','nature');
            CREATE VIRTUAL TABLE asset_fts USING fts5(title,description,tags);
            INSERT INTO asset_fts(rowid,title,description,tags) VALUES(1,'Blue mountain','Fixture','nature');
        """)
    # Use the exact staged API schema constant rather than assuming a version.
    import ast
    constants = ast.parse((converter / 'ConverterAPI.py').read_text())
    schema = next(ast.literal_eval(node.value) for node in constants.body if isinstance(node, ast.Assign)
        and any(isinstance(t, ast.Name) and t.id == 'SEARCH_SCHEMA' for t in node.targets))
    with sqlite3.connect(database) as db:
        db.execute("UPDATE meta SET value=? WHERE key='schema'", (schema,))
    request = Request()
    try:
        request.path = DESKTOP.CONVERTER_API + '/health'
        request.authenticated = False
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 403
        assert owner.converter_service is None
        request.authenticated = True
        assert DESKTOP.proxy_development_converter(request, 'GET')
        assert request.response[0] == 200 and request.response[1]['converter'] is True
        service = owner.converter_service
        with pytest.raises(urllib.error.HTTPError) as caught:
            urllib.request.urlopen(f'http://127.0.0.1:{service.port}' + request.path)
        assert caught.value.code == 403
        request.path = DESKTOP.CONVERTER_API + '/formats'
        assert DESKTOP.proxy_development_converter(request, 'GET')
        assert request.response[0] == 200
        inventory = request.response[1]
        assert inventory['counts']['Assimp'] == 2, inventory
        assert not inventory['errors'], inventory
        rows = {row['name']: row for row in inventory['formats']}
        assert rows['OBJ']['read'] and rows['OBJ']['write']
        assert rows['FBX']['read'] and not rows['FBX']['write']
        assert owner.converter_service is service
        assert DESKTOP.proxy_development_converter(request, 'POST') and request.response[0] == 403
        request.path = DESKTOP.CONVERTER_API + '/jobs'
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 200
        assert request.response[1]['jobs'] == []
        request.path = DESKTOP.CONVERTER_API + '/search?q=blue&source=pd12m&limit=1'
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 200, request.response
        assert request.response[1]['sources'][0]['results'][0]['id'] == 'blue-one'
        request.path = DESKTOP.CONVERTER_API + '/upload'
        boundary = 'cinter-fixture'
        body = (f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="test.png"\r\n'
                f'Content-Type: image/png\r\n\r\nfixture bytes\r\n--{boundary}--\r\n').encode()
        request.headers = {'Host': '127.0.0.1:20300', 'Origin': 'https://example.org',
                           'Content-Type': 'multipart/form-data; boundary=' + boundary, 'Content-Length': str(len(body))}
        request.rfile = io.BytesIO(body)
        assert DESKTOP.proxy_development_converter(request, 'POST') and request.response[0] == 403
        request.headers['Origin'] = 'http://127.0.0.1:20300'
        assert DESKTOP.proxy_development_converter(request, 'POST') and request.response[0] == 200, request.response
        ident = request.response[1]['job']['id']
        assert (tmp_path / 'Native/Progress/Media/Jobs' / ident / 'input/source.png').read_bytes() == b'fixture bytes'
        request.path = DESKTOP.CONVERTER_API + '/jobs'
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[1]['jobs'][0]['id'] == ident
        request.path = DESKTOP.CONVERTER_API + '/remove/' + ident
        request.headers.update({'Content-Type': 'application/json', 'Content-Length': '2'})
        request.rfile = io.BytesIO(b'{}')
        assert DESKTOP.proxy_development_converter(request, 'POST') and request.response[0] == 200
        request.headers = {'Host': '127.0.0.1:20300'}
        request.path = DESKTOP.CONVERTER_API + '/packs/plan'
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 403
        request.path = DESKTOP.CONVERTER_API + '/health'
        owner.browser_debug = False
        monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'developer')
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 200
        assert owner.converter_service is service
        request.authenticated = False
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 403
        request.authenticated = True
        monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'installed')
        assert DESKTOP.proxy_development_converter(request, 'GET') and request.response[0] == 403
    finally:
        if owner.converter_service:
            owner.converter_service.stop()
            assert owner.converter_service.process.poll() == 0


def test_publish_and_craftmaster_command_share_management_owner(monkeypatch):
    import threading
    from collections import deque
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeServerResources as resources
    monkeypatch.setattr(resources, 'resource', lambda name, packaged: REPO.parent / 'CinterForgeServer/ServerSDK' / name)
    from runtime import CinterForgeCraftMasterMap as cm
    owner = SimpleNamespace(craftmaster_admin_lock=threading.RLock(),
        asset_actions_lock=threading.RLock(), asset_actions=deque(),
        craftmaster_admin_process=SimpleNamespace(poll=lambda:None))
    # The same Terminal-owned controller is reused by the command and workspace.
    monkeypatch.setattr(cm, '_admin_ready', lambda: True)
    def unexpected_launch(*args):
        raise AssertionError('Existing management service must be reused')
    monkeypatch.setattr(cm, '_launch_management', unexpected_launch)
    workspace = cm.open_world_report(owner, enqueue=False)
    assert workspace['url'] == 'http://127.0.0.1:20330/admin/'
    assert not owner.asset_actions
    command = cm.open_world_report(owner)
    assert command['url'] == workspace['url']
    assert command['request_id'] != workspace['request_id']
    assert list(owner.asset_actions) == [command]
    cm.open_world_report(owner, enqueue=False)
    assert list(owner.asset_actions) == [command]
    owner.craftmaster_admin_process=None
    with pytest.raises(RuntimeError,match='independently started'):
        cm.open_world_report(owner, enqueue=False)


def test_craftmaster_startup_failure_reports_child_error(tmp_path, monkeypatch):
    import threading
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeServerResources as resources
    monkeypatch.setattr(resources, 'resource', lambda name, packaged: REPO.parent / 'CinterForgeServer/ServerSDK' / name)
    from runtime import CinterForgeCraftMasterMap as cm
    log = tmp_path / 'terminal-management.log'
    log.write_text('Traceback...\nRuntimeError: actual controller error\n')
    child = SimpleNamespace(poll=lambda: 1, returncode=1)
    owner = SimpleNamespace(craftmaster_admin_lock=threading.RLock(),
        craftmaster_admin_process=None, craftmaster_admin_log=log)
    monkeypatch.setattr(cm, '_admin_ready', lambda: False)
    monkeypatch.setattr(cm, '_launch_management', lambda _: child)
    with pytest.raises(RuntimeError, match='actual controller error'):
        cm.ensure_management(owner)


def test_public_registry_origins_only_allowed_in_authored_desktop_shell(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
    class Request(CinterForgeHTTPAuthorization):
        path = '/'
        def __init__(self):
            self.headers_written = {}
            self.wfile = io.BytesIO()
        def send_response(self, code):
            self.code = code
        def send_header(self, name, value):
            self.headers_written[name] = value
        def end_headers(self):
            pass
    for desktop in (False, True):
        request = Request()
        request._send(200, b'test', 'text/html', desktop_shell=desktop)
        policy = request.headers_written['Content-Security-Policy']
        assert ('https://regzips.ucreg.io' in policy) is desktop
        assert ('https://cards.scryfall.io' in policy) is desktop
        assert "frame-ancestors 'none'" in policy
        assert 'http://127.0.0.1:20330' in policy


@pytest.mark.parametrize('mode', ['developer', 'installed'])
def test_craftmaster_resolves_explicit_mode_stage(tmp_path, monkeypatch, mode):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeCommands as commands, CinterForgeSettings as settings
    builds = tmp_path / 'Builds'
    assets = builds / 'Python/Host/mac/arm64/2026.11.23/webapp'
    assets.mkdir(parents=True)
    monkeypatch.setattr(settings, 'ASSETS', assets)
    monkeypatch.setattr(commands.platform, 'system', lambda: 'Darwin')
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', mode)
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(builds))
    developer = builds / 'Applications/CinterForgeCraftMaster/Stage/mac'
    installed = builds / 'CinterForgeCraftMaster/mac'
    for package in (developer, installed):
        binary = package / 'bin/CinterForgeCraftMaster'
        binary.parent.mkdir(parents=True)
        binary.write_bytes(str(package).encode())
        binary.chmod(0o755)
        (package / 'manifest.json').write_text(json.dumps({
            'schema': 'cinterforge.craftmaster.stage.v1', 'platform': 'mac',
            'files': {'bin/CinterForgeCraftMaster': hashlib.sha256(binary.read_bytes()).hexdigest()}}))
    expected = (developer if mode == 'developer' else installed) / 'bin/CinterForgeCraftMaster'
    assert commands._packaged_craftmaster() == expected
    expected.unlink()
    with pytest.raises(RuntimeError, match='Missing packaged CraftMaster'):
        commands._packaged_craftmaster()  # never fall back to the other mode
    if mode == 'developer':
        monkeypatch.setenv('CINTER_BUILDS_ROOT', str(tmp_path))
        with pytest.raises(RuntimeError, match='explicit sibling Builds'):
            commands._packaged_craftmaster()


def test_public_universe_archive_authenticated_fixed_route(monkeypatch):
    events = []
    owner = SimpleNamespace(server_port=20300, log_event=events.append)
    class Request:
        server = owner
        headers = {'Host': '127.0.0.1:20300'}
        path = '/api/universe/public-registry'
        authenticated = False
        def _native_if_display(self): return self.authenticated
        def _json(self, status, body): self.response = status, body
        def _send(self, status, body, content_type): self.response = status, body, content_type
    request = Request()
    calls = []
    def fetch():
        calls.append(DESKTOP.PUBLIC_REGISTRY_ARCHIVE)
        return b'PK\x03\x04fixture'
    monkeypatch.setattr(DESKTOP, 'fetch_public_registry_archive', fetch)
    assert DESKTOP.serve_public_registry_archive(request) and request.response[0] == 403
    assert not calls
    request.authenticated = True
    request.path += '?url=https://example.org'
    assert DESKTOP.serve_public_registry_archive(request) and request.response[0] == 403
    assert not calls
    request.path = '/api/universe/public-registry'
    assert DESKTOP.serve_public_registry_archive(request)
    assert request.response == (200, b'PK\x03\x04fixture', 'application/zip')
    assert calls == ['https://regzips.ucreg.io/reg/Cards.zip']
    def fail(): raise RuntimeError('certificate verification failed')
    monkeypatch.setattr(DESKTOP, 'fetch_public_registry_archive', fail)
    assert DESKTOP.serve_public_registry_archive(request)
    assert request.response == (503, {'error': 'certificate verification failed'})
    assert 'certificate verification failed' in events[-1]



def test_dev_receipt_rejects_internally_consistent_but_stale_stage(tmp_path):
    from host.lifecycle import development as dev
    source, staged = tmp_path / 'source.py', tmp_path / 'stage.py'
    source.write_text('new owner source')
    staged.write_text('old runtime source')
    receipt = dev.Receipts(tmp_path / 'receipts')
    receipt.phases['Host'] = {'source': receipt.fingerprint([source]),
                              'output': receipt.fingerprint([staged])}
    receipt.save()
    calls = []
    def action():
        calls.append('stage')
        staged.write_bytes(source.read_bytes())
    verify = lambda: dev.staged_source_mismatches([(source, staged)])
    assert dev.Receipts(receipt.root).phase('Host', [source], [staged], action, verify=verify)
    assert not dev.Receipts(receipt.root).phase('Host', [source], [staged], action, verify=verify)
    assert calls == ['stage']
    staged.write_text('bad')
    with pytest.raises(RuntimeError, match='produced stale files'):
        dev.Receipts(receipt.root).phase('Host', [source], [staged], lambda: None, verify=verify)
    assert 'Host' not in dev.Receipts(receipt.root).phases


def test_dev_environment_adoption_requires_exact_mac_llama_policy(tmp_path):
    from host.lifecycle import development as dev
    server = tmp_path / 'Server'
    producer = server / 'cf/build_cinterforge/runtime/developer_runtime_bundle.py'
    producer.parent.mkdir(parents=True)
    policy = '-DLLAMA_OPENSSL=OFF -DGGML_NATIVE=OFF -DGGML_OPENMP=OFF'
    producer.write_text('_MAC_LLAMA_CMAKE_ARGS = ' + repr(policy))
    requirements = 'llama-cpp-python==0.3.19\n'
    (server / 'requirements.txt').write_text(requirements)
    archive = tmp_path / 'CinterEnv.zip'
    manifest = {'profile': 'CinterEnv', 'version': '0.1.0', 'inputs': {
        'platform': 'mac', 'arch': 'arm64',
        'requirements_sha256': hashlib.sha256(requirements.encode()).hexdigest(),
        'llama_cpp_cmake_args': '-DLLAMA_OPENSSL=OFF -DGGML_NATIVE=OFF'}}
    def write():
        with zipfile.ZipFile(archive, 'w') as out:
            out.writestr('manifest.json', json.dumps(manifest))
    write()
    assert not dev.environment_current(archive, server, 'CinterEnv')
    manifest['inputs']['llama_cpp_cmake_args'] = policy
    write()
    assert dev.environment_current(archive, server, 'CinterEnv')
    manifest['profile'] = 'RuntimeEnv'
    manifest['inputs'].pop('llama_cpp_cmake_args')
    write()
    assert dev.environment_current(archive, server, 'RuntimeEnv')


def test_dev_runtime_bytecode_cleanup_is_scoped(tmp_path):
    from host.lifecycle import development as dev
    host = tmp_path / 'Host'
    for name in ('webapp/runtime/__pycache__/module.pyc', 'python/__pycache__/worker.pyc',
                 'webapp/runtime/module.py', 'unrelated/__pycache__/module.pyc'):
        file = host / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_text('fixture')
    dev.clear_staged_runtime_bytecode(host)
    assert not (host / 'webapp/runtime/__pycache__').exists()
    assert not (host / 'python/__pycache__').exists()
    assert (host / 'webapp/runtime/module.py').is_file()
    assert (host / 'unrelated/__pycache__/module.pyc').is_file()


def test_numeric_terminal_http_bind_never_calls_dns(monkeypatch):
    import socket
    import http.server
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeWebSockets import NumericHTTPServer
    monkeypatch.setattr(socket, 'getfqdn', lambda *a: pytest.fail('reverse DNS on numeric HTTP bind'))
    with NumericHTTPServer(('127.0.0.1', 0), http.server.BaseHTTPRequestHandler) as server:
        assert server.server_name == '127.0.0.1'
        assert server.server_port == server.socket.getsockname()[1]


@pytest.mark.skipif(os.name == 'nt', reason='POSIX developer runtime lock')
def test_dev_card_service_child_excludes_stage_replacement(tmp_path):
    import sys
    from webapp.runtime.CinterForgeCardService import developer_stage_lock
    builds = tmp_path / 'Builds'
    with developer_stage_lock(builds, exclusive=False) as descriptor:
        process = subprocess.Popen([sys.executable, '-c', 'import sys; sys.stdin.read()'],
                                   stdin=subprocess.PIPE, pass_fds=(descriptor,))
    try:
        # The parent already closed the descriptor. The child still owns it.
        with pytest.raises(RuntimeError, match='Quit CinterForge Terminal'):
            with developer_stage_lock(builds, exclusive=True):
                pytest.fail('live child allowed stage replacement')
    finally:
        process.stdin.close()
        process.wait(timeout=5)
    with developer_stage_lock(builds, exclusive=True):
        with pytest.raises(RuntimeError, match='runtime is being built'):
            with developer_stage_lock(builds, exclusive=False):
                pytest.fail('build allowed a new runtime')
    with developer_stage_lock(builds, exclusive=False):
        pass


def test_dev_runtime_guard_detects_legacy_listener(monkeypatch):
    from host.lifecycle import development as dev
    class Listener:
        def __enter__(self): return self
        def __exit__(self, *args): pass
        def settimeout(self, timeout): pass
        def connect_ex(self, address): return 0 if address[1] == 20380 else 61
    monkeypatch.setattr(dev.socket, 'socket', lambda *args: Listener())
    with pytest.raises(RuntimeError, match='Runtime port 20380 is active'):
        dev.require_stopped_developer_runtime()


def test_card_service_stage_replaces_verified_tree_by_rename(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    builds = tmp_path / 'Builds'
    archive = builds / 'Applications/CinterForgeServer/Staged/0.1.0/Environments/mac/arm64/CinterEnv.zip'
    archive.parent.mkdir(parents=True)
    member = 'python/bin/python'
    payload = b'new verified interpreter'
    with zipfile.ZipFile(archive, 'w') as output:
        info = zipfile.ZipInfo(member)
        info.external_attr = 0o100755 << 16
        output.writestr(info, payload)
        output.writestr('manifest.json', json.dumps({
            'schema': 'cinterforge.python-environment.candidate.v1', 'version': '0.1.0',
            'profile': 'CinterEnv', 'inputs': {'platform': 'mac', 'arch': 'arm64'},
            'files': {member: {'sha256': hashlib.sha256(payload).hexdigest(),
                               'size': len(payload), 'mode': 0o755}}}))
    destination = builds / dev.DEV / 'CardService'
    (destination / 'python/bin').mkdir(parents=True)
    (destination / member).write_bytes(b'old interpreter')
    def app(source, output):
        output.mkdir(); (output / 'CinterCore.py').write_text('new application')
    def catalog(source, output, **kwargs):
        output.mkdir(); (output / 'catalog.json').write_text('{}')
    monkeypatch.setattr(STAGE, 'stage_card_application', app)
    monkeypatch.setattr(STAGE, 'stage_card_catalog', catalog)
    real_rmtree = dev.shutil.rmtree
    def guarded_rmtree(path, *args, **kwargs):
        assert Path(path) != destination, 'live tree must never be deleted in place'
        return real_rmtree(path, *args, **kwargs)
    monkeypatch.setattr(dev.shutil, 'rmtree', guarded_rmtree)
    STAGE.stage_card_service(builds, 'mac', 'arm64', destination)
    assert (destination / member).read_bytes() == payload
    assert (destination / 'Application/CinterCore.py').read_text() == 'new application'
    assert not list((builds / 'Intermediates/CinterForgeTerminal/CardServiceTransactions').iterdir())

    # Reproduce the logged failure after commit, with a detached Previous
    # tree and no completed receipt. The verified live Python is reused.
    scratch = builds / 'Intermediates/CinterForgeTerminal/CardServiceTransactions'
    stale = scratch / 'dev-stage-interrupted' / 'Previous/python/lib/site-packages'
    stale.mkdir(parents=True)
    (stale / 'old.py').write_text('detached previous environment')
    inode = (destination / member).stat().st_ino
    STAGE.stage_card_service(builds, 'mac', 'arm64', destination, reuse_environment=True)
    assert (destination / member).stat().st_ino == inode
    assert not list(scratch.iterdir())
    # A corrupted live Python cannot be adopted.
    (destination / member).write_bytes(b'bad interpreter')
    STAGE.stage_card_service(builds, 'mac', 'arm64', destination, reuse_environment=True)
    assert (destination / member).read_bytes() == payload
    # A legacy interrupted cleanup may have removed Previous entirely, or
    # left macOS debris alongside a partial Previous. These are disposable.
    empty = scratch / 'dev-stage-empty'
    empty.mkdir()
    debris = scratch / 'dev-stage-macos'
    (debris / 'Previous/python/lib').mkdir(parents=True)
    (debris / '.DS_Store').write_bytes(b'Finder metadata')
    (debris / '._Previous').write_bytes(b'AppleDouble')
    (debris / '__MACOSX').mkdir()
    # A failed rollback may leave Candidate and Previous. Do not discard
    # either until Python, the application and the Catalog are all current.
    rollback = scratch / 'dev-stage-rollback'
    (rollback / 'Candidate').mkdir(parents=True)
    (rollback / 'Previous').mkdir()
    (rollback / 'Previous/payload').write_text('preserve until full stage')
    def fail_catalog(*args, **kwargs):
        raise RuntimeError('catalog verification failed')
    monkeypatch.setattr(STAGE, 'stage_card_catalog', fail_catalog)
    with pytest.raises(RuntimeError, match='catalog verification failed'):
        STAGE.stage_card_service(builds, 'mac', 'arm64', destination, reuse_environment=True)
    assert (rollback / 'Previous/payload').read_text() == 'preserve until full stage'
    assert empty.is_dir() and debris.is_dir()
    # A complete stage makes even rollback remnants obsolete: all contents
    # are build-owned and have been freshly validated or generated.
    monkeypatch.setattr(STAGE, 'stage_card_catalog', catalog)
    inode = (destination / member).stat().st_ino
    STAGE.stage_card_service(builds, 'mac', 'arm64', destination, reuse_environment=True)
    assert (destination / member).stat().st_ino == inode
    assert not list(scratch.iterdir())
    # Unexpected transaction contents are not silently deleted.
    unexpected = scratch / 'dev-stage-unexpected' / 'Unexpected.txt'
    unexpected.parent.mkdir()
    unexpected.write_text('not owned by the transaction contract')
    with pytest.raises(RuntimeError, match='Unexpected Card service transaction member: .*Unexpected.txt'):
        STAGE.stage_card_service(builds, 'mac', 'arm64', destination, reuse_environment=True)
    assert unexpected.is_file()


@pytest.mark.skipif(os.name == 'nt', reason='POSIX symlink fixture')
def test_card_service_transaction_rejects_unsafe_paths(tmp_path):
    scratch = tmp_path / 'Transactions'
    scratch.mkdir()
    outside = tmp_path / 'Outside'
    outside.mkdir()
    sentinel = outside / 'sentinel'
    sentinel.write_text('do not remove')
    transaction = scratch / 'dev-stage-link'
    transaction.symlink_to(outside, target_is_directory=True)
    with pytest.raises(RuntimeError, match='Unsafe Card service transaction:'):
        STAGE._cleanup_superseded_transactions(scratch)
    assert sentinel.is_file()
    transaction.unlink()
    transaction.mkdir()
    (transaction / 'Previous').symlink_to(outside, target_is_directory=True)
    with pytest.raises(RuntimeError, match='Unexpected Card service transaction member:'):
        STAGE._cleanup_superseded_transactions(scratch)
    assert sentinel.is_file()


@pytest.mark.parametrize('persistent', [False, True])
def test_dev_tree_replaces_once_and_reconciles_nested_cleanup(tmp_path, monkeypatch, persistent):
    import errno
    import shutil
    from host.lifecycle import development as dev
    destination = tmp_path / 'CardService'
    previous = destination / 'python/site-packages'
    previous.mkdir(parents=True)
    (previous / 'old').write_text('old')
    scratch = tmp_path / 'Transactions'
    real_rmdir = os.rmdir
    injections = []

    def rmdir(path, *args, **kwargs):
        if Path(path).name == 'site-packages' and (persistent or not injections):
            injections.append(path)
            raise OSError(errno.ENOTEMPTY, 'Directory not empty', str(path))
        return real_rmdir(path, *args, **kwargs)

    def populate(stage):
        stage.mkdir()
        (stage / 'payload').write_text('new')

    monkeypatch.setattr(os, 'rmdir', rmdir)
    if persistent:
        with pytest.raises(OSError, match='Directory not empty'):
            dev.replace_tree(destination, populate, scratch=scratch)
        assert list(scratch.iterdir())
        assert len(injections) == 4
    else:
        dev.replace_tree(destination, populate, scratch=scratch)
        assert len(injections) == 1
        assert not list(scratch.iterdir())
    assert (destination / 'payload').read_text() == 'new'


@pytest.mark.parametrize('case', ['root', 'nested', 'persistent', 'permission', 'live', 'live-on-retry', 'wrong-root', 'non-acceptance', 'symlink'])
def test_native_acceptance_cleanup_reconciles_only_stopped_owned_run(tmp_path, monkeypatch, capsys, case):
    """Exercise the actual acceptance cleanup and ServerSDK on real trees."""
    import errno
    from host.lifecycle.test import _cleanup_acceptance_run
    install = tmp_path / 'CinterForge'
    app = 'CinterForgeAcceptance-' + 'a' * 20
    run = install / 'Servers/Bedrock/Run' / app
    nested = run / 'worlds' / 'TestGrounds'
    nested.mkdir(parents=True)
    (nested / 'fixture').write_text('disposable')
    normal = run.parent / 'CinterForgeTerminal'
    normal.mkdir()
    sentinel = normal / 'world'
    sentinel.write_text('authoritative')
    attempts = []
    real_rmdir = os.rmdir
    manager = SimpleNamespace(user_install=True, app=app, install_root=install,
                              run_root=run, _live_session_locked=lambda: (
                                  42 if case == 'live' or (case == 'live-on-retry' and attempts) else None,
                                  False, False))
    if case == 'wrong-root':
        manager.run_root = normal
    elif case == 'non-acceptance':
        manager.app = normal.name
    elif case == 'symlink':
        alias = run.parent / ('CinterForgeAcceptance-' + 'b' * 20)
        alias.symlink_to(normal, target_is_directory=True)
        manager.run_root, manager.app = alias, alias.name

    def rmdir(path, *args, **kwargs):
        target = run.name if case in ('root', 'live-on-retry') else nested.name
        if Path(path).name == target and case in ('root', 'nested', 'persistent', 'permission', 'live-on-retry'):
            if not attempts or case in ('persistent', 'permission'):
                attempts.append(path)
                code = errno.EACCES if case == 'permission' else errno.ENOTEMPTY
                raise OSError(code, os.strerror(code), str(path))
        return real_rmdir(path, *args, **kwargs)

    monkeypatch.setattr(os, 'rmdir', rmdir)
    if case in ('root', 'nested'):
        _cleanup_acceptance_run(manager)
        assert not run.exists()
        assert len(attempts) == 1
        assert 'Reconciled transient cleanup' in capsys.readouterr().out
    elif case in ('persistent', 'permission'):
        with pytest.raises(OSError) as error:
            _cleanup_acceptance_run(manager)
        assert error.value.errno == (errno.ENOTEMPTY if case == 'persistent' else errno.EACCES)
        assert len(attempts) == (4 if case == 'persistent' else 1)
        assert run.exists()
    else:
        with pytest.raises(RuntimeError, match='Refusing cleanup|Unsafe Bedrock acceptance Run'):
            _cleanup_acceptance_run(manager)
        assert run.exists()
        assert len(attempts) == (1 if case == 'live-on-retry' else 0)
    assert sentinel.read_text() == 'authoritative'


def test_managed_node_archive_launchers_repair_and_verify(tmp_path, monkeypatch):
    """Reproduce the old flattened ZIP with real Node and relative JS imports."""
    from webapp.runtime.CinterForgeNodeTools import (NAMES, MEMBER_PREFIX, cli_relative,
        launcher_bytes, packaged_launchers, repair_flattened_launchers, verified_derived_launcher)
    from host.lifecycle.universal_package import _files_under, _release_file_mode
    import hashlib
    import shutil
    import subprocess
    node = shutil.which('node')
    if not node:
        pytest.skip('requires a real Node executable')
    native = tmp_path / 'Application Support/CinterForge'
    prefix = native / 'Toolchains/mac/env'
    binary = prefix / 'bin'
    binary.mkdir(parents=True)
    shutil.copy2(node, binary / 'node')
    lib = prefix / 'lib/node_modules/npm/lib'
    lib.mkdir(parents=True)
    (lib / 'cli.js').write_text("module.exports = () => console.log('fixture ' + process.argv.slice(2).join(' '));\n")
    for name in NAMES:
        cli = prefix / cli_relative(name)
        cli.parent.mkdir(parents=True, exist_ok=True)
        cli.write_text("#!/usr/bin/env node\nrequire('../lib/cli.js')();\n")
        cli.chmod(0o755)
        (binary / name).symlink_to('../' + cli_relative(name))
    assets = _files_under(prefix, MEMBER_PREFIX.rstrip('/'))
    overrides = packaged_launchers(prefix)
    assert set(overrides) == {MEMBER_PREFIX + 'bin/' + n for n in NAMES}
    assert all(_release_file_mode(k, v) == 0o755 for k, v in overrides.items())
    # Legacy archive flattened the upstream link into a regular executable.
    files = {k: hashlib.sha256(v.read_bytes()).hexdigest() for k, v in assets.items()}
    for name in NAMES:
        alias = binary / name
        alias.unlink()
        shutil.copy2(prefix / cli_relative(name), alias)
    env = dict(os.environ, PATH=str(binary) + os.pathsep + os.environ.get('PATH', ''))
    failed = subprocess.run([str(binary / 'npm'), '--version'], env=env, capture_output=True, text=True)
    assert failed.returncode and "Cannot find module '../lib/cli.js'" in failed.stderr
    repair_flattened_launchers(prefix, files)
    for name in NAMES:
        alias = binary / name
        assert not alias.is_symlink() and alias.read_bytes() == launcher_bytes(name)
        assert subprocess.check_output([str(alias), '--version', 'two words'], env=env, text=True).strip() == 'fixture --version two words'
        assert verified_derived_launcher(prefix, MEMBER_PREFIX + 'bin/' + name, files)
    old_stat = (binary / 'npm').stat().st_mtime_ns
    repair_flattened_launchers(prefix, files)
    assert (binary / 'npm').stat().st_mtime_ns == old_stat
    # The archive receipt is still the original hash, not an invented hash.
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeDevTools as sdk
    monkeypatch.setattr(sdk, 'application_root', lambda: native)
    builds = tmp_path / 'Builds'
    assert sdk._verify_installed_members(builds, builds / 'dummy', {'files': files})
    (prefix / cli_relative('npm')).write_text('tampered')
    assert not sdk._verify_installed_members(builds, builds / 'dummy', {'files': files})


def test_managed_node_repair_refuses_unverified_legacy_launcher(tmp_path):
    from webapp.runtime.CinterForgeNodeTools import cli_relative, repair_flattened_launchers
    prefix = tmp_path / 'env'
    alias = prefix / 'bin/npm'
    alias.parent.mkdir(parents=True)
    cli = prefix / cli_relative('npm')
    cli.parent.mkdir(parents=True)
    cli.write_text('#!/usr/bin/env node\nrequire("../lib/cli.js")()\n')
    alias.write_bytes(cli.read_bytes())
    with pytest.raises(RuntimeError, match='does not match archive receipt'):
        repair_flattened_launchers(prefix, {})
    assert alias.read_bytes() == cli.read_bytes()


def test_integrated_converter_directory_index_is_authenticated(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeHTTPRoutes import _webapp_static_file
    from runtime import CinterForgeDesktop as desktop
    monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'developer')
    site = desktop.desktop_site(tmp_path)
    path = site / 'creative-suite/media-encoder/MediaEncoder/index.html'
    path.parent.mkdir(parents=True)
    path.write_text('<html>Actual Converter entrypoint</html>')
    response = []
    handler = SimpleNamespace(server=SimpleNamespace(builds=tmp_path, server_port=20300),
                              headers={'Host':'127.0.0.1:20300'}, _native_if_display=lambda: True,
                              _send=lambda *args, **kwargs: response.append((args, kwargs)))
    route = '/creative-suite/media-encoder/MediaEncoder/'
    assert desktop.serve_desktop(handler, route, tmp_path, _webapp_static_file)
    assert response[0][0][0:2] == (200, path.read_bytes())
    assert response[0][1]['same_origin_frame'] is True
    assert not desktop.serve_desktop(handler, '/creative-suite/media-encoder/missing/', tmp_path, _webapp_static_file)
    assert not desktop.serve_desktop(handler, '/creative-suite/media-encoder/../', tmp_path, _webapp_static_file)
    handler._native_if_display = lambda: False
    assert not desktop.serve_desktop(handler, route, tmp_path, _webapp_static_file)


def test_dev_webapp_requires_canonical_catalog_contract(tmp_path, monkeypatch):
    from host.lifecycle import development as dev
    web, builds = tmp_path / 'WebApp', tmp_path / 'Builds'
    producer = web / 'tools/build_integrated_webapps.py'
    producer.parent.mkdir(parents=True)
    producer.write_text('# owner source')
    catalog = builds / 'Intermediates/Packs/manifest.json'
    catalog.parent.mkdir(parents=True)
    catalog.write_text('{"count": 0, "packs": []}')
    calls = []
    monkeypatch.setattr(dev, 'run', lambda cwd, *args, **kwargs: calls.append((cwd, args, kwargs)))
    site = builds / 'Intermediates/CinterForgeTerminal/Dev/WebApp'
    dev.build_integrated_webapp(web, builds, site, '/fixture/hugo', {})
    assert len(calls) == 1
    assert calls[0][0] == web
    assert calls[0][1][-2:] == ('--collection-catalog-sha256', dev.sha(catalog))
    catalog.unlink()
    with pytest.raises(RuntimeError, match='Canonical Pack catalog missing'):
        dev.build_integrated_webapp(web, builds, site, '/fixture/hugo', {})
    assert len(calls) == 1


def test_release_webapp_replaces_stale_bundle_and_preserves_verified_site(tmp_path, monkeypatch):
    """Run the actual native release owner subprocess; substitute only absent compiler/owner outputs."""
    import sys
    from host.lifecycle import development as dev
    from host.lifecycle.webapp_dependency import BUNDLE, SITE, workspace_site_files
    from host.lifecycle.webapp_dependency import _REQUIRED
    builds = tmp_path / 'Builds'
    def write(relative, text):
        path = builds / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
        return path
    # An obsolete site can have a completely valid self-manifest.
    for name in _REQUIRED:
        write(SITE / name, 'old site')
    old_manifest = {'schema': 'cinterforge.webapp.bundle.v1', 'version': '2026',
                    'launchable_webapps': ['CinterForgeWebApp'],
                    'files': {f'websites/dev/{name}': dev.sha(builds / SITE / name) for name in _REQUIRED}}
    write(BUNDLE / 'manifest.json', json.dumps(old_manifest))
    assert workspace_site_files(builds)['index.html'].read_text() == 'old site'
    published = {'schema': 'cinterforge.plugins.distribution.v2', 'family': 'Native',
                 'channel': 'beta', 'catalog': {'collection': [{'content_id': 'PACK-Published'}]}}
    publication = write('Packs/Manifest/plugins_distribution.json', json.dumps(published))
    write('Intermediates/Packs/manifest.json', '{"count":1,"packs":[{"content_id":"PACK-Private"}]}')
    write('Intermediates/Plugins/FAQ/Approved/catalog.json',
          '{"schema":"cinterforge.plugins.browser-packs.v1","packs":[]}')
    for name in ('out/vs/code/browser/workbench/workbench.html',
                 'out/vs/code/browser/workbench/workbench.css',
                 'out/vs/code/browser/workbench/workbench.js', 'out/nls.messages.js'):
        write('InteractiveFiction/CodeOSS/Web/' + name, 'owner Code fixture')
    for name in ('index.html', 'dist/bundle.js'):
        write('Applications/CinterForgeTerminal/Dependencies/Voxel/Web/' + name, 'owner Voxel fixture')
    # Use a verified small Converter artifact, not a fabricated production fallback.
    converter = builds / 'CreativeSuite/Built/cfconverter/web/2026'
    sys.path.insert(0, str(WEBAPP / 'tools'))
    try:
        from web_lifecycle.creative_tools import CONVERTER_REQUIRED
    finally:
        sys.path.pop(0)
    files = {name: dev.sha(write(converter.relative_to(builds) / name, 'converter fixture'))
             for name in CONVERTER_REQUIRED}
    write(converter.relative_to(builds) / 'manifest.json', json.dumps({
        'schema': 'cinterforge.cfconverter.v1', 'key': 'cfconverter', 'version': '2026',
        'frontend': 'frontend', 'source_files': files}))
    hugo = tmp_path / 'hugo'
    script = '#!/usr/bin/env python3\nfrom pathlib import Path\nimport sys, shutil, re\nargs = sys.argv\nsource = Path(args[args.index(\'--source\') + 1])\nsite = Path(args[args.index(\'--destination\') + 1])\nsite.mkdir(parents=True, exist_ok=True)\nif source.name == \'studio\':\n    for name in (\'index.html\', \'css/app.css\', \'js/app.js\'):\n        p = site / name\n        p.parent.mkdir(parents=True, exist_ok=True)\n        p.write_text(\'terrain fixture\')\nelse:\n    for name in (\'Code/CinterForge.js\', \'Code/Workspaces/Workspaces.json\',\n                 \'Code/Libs/Babylon/9.26.1/babylon.js\', \'Code/Libs/Babylon/9.26.1/babylonjs.loaders.min.js\'):\n        p = site / name\n        p.parent.mkdir(parents=True, exist_ok=True)\n        shutil.copy2(source / \'static\' / name, p)\n    symbols = \'\'.join(\'<symbol id="icon-\' + re.sub(r\'[^A-Za-z0-9_-]+\', \'-\', p.stem).lower() + \'"></symbol>\'\n                      for p in (source / \'Assets/svg\').glob(\'*.svg\'))\n    (site / \'index.html\').write_text(\'<html><svg>\' + symbols + \'</svg></html>\')\n'
    hugo.write_text(script)
    hugo.chmod(0o755)
    monkeypatch.setenv('CINTER_HUGO', str(hugo))
    monkeypatch.delenv('CINTERFORGE_IF_PUBLIC_GAMES_CATALOG', raising=False)
    monkeypatch.delenv('CINTERFORGE_IF_PUBLIC_GAMES_CATALOG_URL', raising=False)
    dev.build_release_webapp(REPO, builds)
    site = builds / SITE
    assert (site / 'Code/CinterForge.js').read_bytes() == (WEBAPP / 'static/Code/CinterForge.js').read_bytes()
    catalog = site / 'data/cinterforge_packs.json'
    assert json.loads(catalog.read_text())['packs'] == published['catalog']['collection']
    stamp = (site / 'index.html').stat().st_mtime_ns
    dev.build_release_webapp(REPO, builds)
    assert (site / 'index.html').stat().st_mtime_ns == stamp
    published['catalog']['collection'][0]['content_id'] = 'PACK-Updated'
    publication.write_text(json.dumps(published))
    dev.build_release_webapp(REPO, builds)
    assert json.loads(catalog.read_text())['packs'] == published['catalog']['collection']
    before = dev.sha(site / 'index.html')
    hugo.write_text(script.replace("+ symbols +", "+ '' +"))
    with pytest.raises(subprocess.CalledProcessError):
        dev.build_release_webapp(REPO, builds)
    assert dev.sha(site / 'index.html') == before
    workspace_site_files(builds)


def test_dev_documentation_receipt_rebuilds_only_when_needed(tmp_path, monkeypatch, capsys):
    from host.lifecycle import development as dev, documentation as docs
    repo = tmp_path / 'CinterForgeTerminal'
    source = repo / 'docs/Documentation/01 - User Manual.md'
    source.parent.mkdir(parents=True)
    source.write_text('# User Manual')
    builds = tmp_path / 'Builds'
    builds.mkdir()
    runtime = builds / 'RuntimeEnv.zip'
    runtime.write_bytes(b'verified runtime fixture')
    pdf = docs.built_pdf(builds)
    calls = []
    def render(root, output_root, *, developer):
        assert root == repo and output_root == builds and developer
        calls.append(source.read_text())
        pdf.parent.mkdir(parents=True, exist_ok=True)
        pdf.write_bytes(b'%PDF-1.4\n' + source.read_bytes())
        return pdf
    monkeypatch.setattr(docs, 'build_documentation', render)
    monkeypatch.setattr(docs, 'developer_browser_available', lambda _: False)
    receipts = builds / dev.DEV
    assert dev.refresh_dev_documentation(dev.Receipts(receipts), repo, builds, runtime) == pdf
    assert not pdf.exists() and not calls
    assert 'no compatible installed' in capsys.readouterr().out
    monkeypatch.setattr(docs, 'developer_browser_available', lambda _: True)
    def refresh(): return dev.refresh_dev_documentation(dev.Receipts(receipts), repo, builds, runtime)
    assert refresh() == pdf and calls == ['# User Manual']
    assert refresh() == pdf and len(calls) == 1
    source.write_text('# Updated User Manual')
    refresh()
    assert len(calls) == 2
    pdf.unlink()
    refresh()
    assert len(calls) == 3
    pdf.write_bytes(b'not a PDF')
    refresh()
    assert len(calls) == 4
    staged = builds / 'Host/webapp/data' / docs.PDF_NAME
    assert dev.staged_source_mismatches([(pdf, staged)]) == [str(staged)]
    staged.parent.mkdir(parents=True)
    staged.write_bytes(pdf.read_bytes())
    assert dev.staged_source_mismatches([(pdf, staged)]) == []


@pytest.mark.parametrize('problem', ['missing', 'corrupt', 'symlink'])
def test_projects_folder_is_independent_of_generated_handbook(tmp_path, monkeypatch, capsys, problem):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeCode import CinterForgeCodeWorkspace
    from runtime.CinterForgeStoryFolders import LOBBY
    monkeypatch.setenv('CINTER_USER_HOME', str(tmp_path))
    monkeypatch.delenv('CINTERFORGE_ASSETS_ROOT', raising=False)
    state = tmp_path / 'State'
    projects, assets = tmp_path / 'Projects', tmp_path / 'Assets'
    projects.mkdir(); assets.mkdir()
    (projects / LOBBY).mkdir()  # Existing project must not be replaced.
    pdf = tmp_path / 'Stage' / CinterForgeCodeWorkspace.DOCUMENTATION_PDF
    pdf.parent.mkdir()
    target = projects / pdf.name
    target.write_bytes(b'%PDF-1.4\nprevious copy')
    if problem == 'corrupt':
        pdf.write_bytes(b'invalid')
    elif problem == 'symlink':
        pdf.symlink_to(target)
    workspace = CinterForgeCodeWorkspace(state, system='mac', documentation=REPO / 'docs/Documentation', documentation_pdf=pdf)
    def choose(group, path):
        return workspace.operation({'operation':'application-command', 'args':['story','folders',group,str(path)]})
    assert choose('projects', projects)['project_folder'] == str(projects)
    assert choose('assets', assets)['folders_ready']
    assert workspace.operation({'operation':'prepare-code'})['folders_ready']
    assert json.loads(workspace.state_file.read_text())['project_folder'] == str(projects)
    assert target.read_bytes() == b'%PDF-1.4\nprevious copy'
    assert 'Documentation PDF unavailable; continuing with Story folders' in capsys.readouterr().out
    # Once the real handbook is staged, the same operation updates the copy.
    if pdf.is_symlink(): pdf.unlink()
    pdf.write_bytes(b'%PDF-1.4\ncurrent copy')
    assert workspace.operation({'operation':'prepare-code'})['folders_ready']
    assert target.read_bytes() == pdf.read_bytes()



def test_native_local_identity_concurrent_and_corrupt(tmp_path, monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    monkeypatch.syspath_prepend(str(REPO.parent / 'CinterForgeServer'))
    from cf.io.CinterIO import local_card_identity
    root = tmp_path / 'Native'
    with ThreadPoolExecutor(max_workers=8) as pool:
        results = list(pool.map(lambda _: local_card_identity(root), range(16)))
    assert all(result == results[0] for result in results)
    assert results[0]['active_publisher_code'] == results[0]['cinterforge_id']
    assert local_card_identity(root) == results[0]
    (root / 'Settings/Identity.json').write_text('{}')
    with pytest.raises(RuntimeError, match='refusing to regenerate'):
        local_card_identity(root)


@pytest.mark.parametrize('section', ['Downloaded', 'BuiltIn'])
def test_native_sd_model_projection(tmp_path, monkeypatch, section):
    monkeypatch.syspath_prepend(str(REPO.parent / 'CinterForgeServer'))
    from cf.io.CinterPluginCatalog import native_generation_model
    model = {'id': 'stable-diffusion-1-5', 'selection_kind': 'sd_model',
             'model_runtime': 'diffusers', 'model_family': 'sd15',
             'model_path': 'SD 1.5/stable-diffusion-1-5', 'dlc_path': 'SD 1.5'}
    assert native_generation_model(tmp_path, model) is None
    folder = tmp_path / section / model['id']
    # These are file-layout fixtures, not model weights or inference acceptance.
    files = ('model_index.json', 'scheduler/scheduler_config.json', 'tokenizer/vocab.json',
             'tokenizer/merges.txt', 'text_encoder/config.json', 'text_encoder/model.safetensors',
             'unet/config.json', 'unet/diffusion_pytorch_model.safetensors', 'vae/config.json',
             'vae/diffusion_pytorch_model.safetensors')
    for relative in files:
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text('layout fixture')
    row = native_generation_model(tmp_path, model)
    assert row['baked_diffusers_dir'] == f'{section}/{model["id"]}'
    assert row['installed'] is True
    (folder / files[-1]).unlink()
    assert native_generation_model(tmp_path, model) is None



@pytest.mark.parametrize('route', ['/native/forge-models', '/native/forge-generation'])
def test_native_forge_model_routes(route):
    for method in ('GET', 'POST'):
        blocked = Handler('/card-service' + route, native=False)
        assert DESKTOP.proxy_card_service(blocked, method)
        assert blocked.response[0] == 403 and not blocked.calls
        handler = Handler('/card-service' + route, origin='http://127.0.0.1:20300')
        assert DESKTOP.proxy_card_service(handler, method)
        assert handler.calls == [(method, route)]


def test_native_mitsua_acquisition_receipt(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO.parent / 'CinterForgeServer'))
    from cf.io import CinterPluginCatalog as catalog
    import shutil
    staged = tmp_path / 'Application'
    for name in STAGE.MODEL_ACQUISITION_FILES:
        path = staged / 'PluginsModelAcquisition' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(REPO.parent / 'CinterForgePlugins' / name, path)
    monkeypatch.setattr(catalog, '__file__', str(staged / 'cf/io/CinterPluginCatalog.py'))
    row, = catalog.desktop_forge_generation_models()
    assert row['id'] == 'mitsua-diffusion-one'
    assert row['revision'] == '6743e0024fdd025c5733ddf6b024190a0803b7c7'
    models = tmp_path / 'Models'
    folder = models / row['model_path']
    files = ('model_index.json', 'scheduler/scheduler_config.json', 'tokenizer/vocab.json',
             'tokenizer/merges.txt', 'text_encoder/config.json', 'text_encoder/model.safetensors',
             'unet/config.json', 'unet/diffusion_pytorch_model.safetensors', 'vae/config.json',
             'vae/diffusion_pytorch_model.safetensors')
    for relative in files:
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'fixture')
    assert catalog.native_generation_model(models, row) is None
    (folder / 'cinterforge-model.json').write_text(json.dumps({'repo_id': row['repository'], 'sha': row['revision'], 'sizes': {name: 7 for name in files}}))
    assert catalog.native_generation_model(models, row)['installed']
    status, = catalog.desktop_forge_model_status(tmp_path)
    assert status['installed'] and not status['inference_verified']
    (folder / files[-1]).write_bytes(b'truncated')
    assert catalog.native_generation_model(models, row) is None
    (folder / 'cinterforge-model.json').write_text('{bad receipt')
    assert catalog.native_generation_model(models, row) is None

def test_native_cinter_rag_owner_and_gguf_loader_diagnostics(tmp_path):
    # Real CinterBrain and runtime, with external Card EXIF and llama.cpp
    # replaced by small boundary doubles; no claim of native model inference.
    script = r'''
import sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
uci = types.ModuleType("cf.io.CinterUCI")
uci.UCI = object
uci.writeEXIF = lambda *args: None
uci.get_embedded_asset_from_card = lambda *args: None
uci.get_cached_embedded_json_blobs = lambda *args: {}
sys.modules[uci.__name__] = uci
from cf.ai import CinterAIRuntime as runtime, CinterBrain as brain
for template, publisher in (("CONV-CINTER", "CFHELP"), ("CONV-HOPE", "HOPE")):
    manifest = dict(schema="cinterforge.rag.manifest.v1", template_id=template,
                    owner_template=template, corpus_id="rag.cinter", rag_pack_id="rag.cinter",
                    topic_id="cinter", game="cinter", publisher="CINTER")
    assert brain._manifest_declares_expected_card_identity(manifest, template+".jpg", "rag.cinter")
    assert manifest["publisher"] == publisher
    assert brain._manifest_declares_expected_card_identity(manifest, template+".jpg", "rag.cinter")
    assert not brain._manifest_declares_expected_card_identity(dict(manifest, publisher="CINTER", corpus_id="rag.magic"), template+".jpg", "rag.cinter")
    assert not brain._manifest_declares_expected_card_identity(dict(manifest, publisher="OTHER"), template+".jpg", "rag.cinter")
    assert not brain._manifest_declares_expected_card_identity(dict(manifest, owner_template="CONV-SCRY"), template+".jpg", "rag.cinter")
root = Path(sys.argv[2])
# Exercise actual discovery ordering and scope with the same corpus ID.
for template in ("CONV-HOPE", "CONV-CINTER"):
    (root / (template + ".jpg")).write_bytes(b"card fixture")
brain._iter_payload_card_paths = lambda: [str(root / (t + ".jpg")) for t in ("CONV-HOPE", "CONV-CINTER")]
def card_manifest(path, names):
    owner = Path(path).stem
    return dict(schema="cinterforge.rag.manifest.v1", template_id=owner,
                owner_template=owner, corpus_id="rag.cinter", rag_pack_id="rag.cinter",
                topic_id="cinter", game="cinter", publisher="CINTER")
brain._read_payload_json_asset = card_manifest
packs = brain.discover_rag_packs()
assert len(packs) == 2
assert [p["owner_template"] for p in packs if brain._rag_matches_conversation(p, "CONV-CINTER")] == ["CONV-CINTER"]
assert [p["owner_template"] for p in packs if brain._rag_matches_conversation(p, "CONV-HOPE")] == ["CONV-HOPE"]
pleias = runtime.CinterTextRequest(prompt="hello", model_id="pleias-rag-1b-q4_k_m", model_path="Pleias-RAG-1B-Q4_K_M.gguf")
adapter = runtime.CinterGGUFTextRuntime()
assert adapter._format_prompt(pleias) == "<|query_start|>hello<|query_end|>\n<|answer_start|>"
pleias.rag_query = "Where is the Lobby?"
pleias.rag_sources = ("The Lobby is in Everwake.", "The map shows Everwake.")
formatted = adapter._format_prompt(pleias)
assert formatted.startswith("<|query_start|>Where is the Lobby?<|query_end|>")
assert "<|source_start|><|source_id|>1 The Lobby is in Everwake.<|source_end|>" in formatted
assert "<|source_start|><|source_id|>2 The map shows Everwake.<|source_end|>" in formatted
assert formatted.endswith("<|language_start|>")
assert "You are Cinter" not in formatted and "hello" not in formatted
class MockTokenizer:
    def get_vocab(self): return {"<|answer_end|>": 9, "<|query_start|>": 10, "<|end_of_text|>": 11,
                                 "<|answer_start|>": 12, "<|draft_start|>": 13, "<|source_id|>": 14}
    def encode(self, text, add_special_tokens):
        assert not add_special_tokens
        self.prompt = text
        return [3,4]
    def decode(self, ids, skip_special_tokens):
        assert not skip_special_tokens
        assert ids == [5,6,7]
        return self.output
class MockLlama:
    def __init__(self): self.tokenizer_ = types.SimpleNamespace(hf_tokenizer=MockTokenizer())
    def n_ctx(self): return 4096
    def token_eos(self): return 11
    def generate(self, tokens, **kwargs):
        assert tokens == [3,4]
        assert kwargs['temp'] == pleias.temperature and kwargs['reset']
        if pleias.conversation_mode == 'direct' and not pleias.rag_sources:
            assert len(kwargs['logits_processor']) == 1
            import numpy as np
            scores = kwargs['logits_processor'][0]([], np.zeros(15, dtype=np.float32))
            assert np.isneginf(scores[[12,13,14]]).all()
            assert (scores[:12] == 0).all()  # ordinary tokens and stop tokens unchanged
        else:
            assert 'logits_processor' not in kwargs
        yield from [5,6,7,9,100]
mock = MockLlama()
adapter._load_llama = lambda request: mock
mock.tokenizer_.hf_tokenizer.output = "<|language_end|>draft<|answer_start|>Everwake."
assert adapter.generate(pleias) == "Everwake."
assert mock.tokenizer_.hf_tokenizer.prompt == formatted
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|>The Lobby is in <ref name="<|source_id|>1">Everwake</ref>.'
assert adapter.generate(pleias) == "The Lobby is in Everwake."
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|><ref name="<|source_id|>9">Missing source</ref>'
try: adapter.generate(pleias)
except RuntimeError as exc: assert "source that was not supplied" in str(exc)
else: raise AssertionError("invented source accepted")
mock.tokenizer_.hf_tokenizer.output = "<|draft_start|>unfinished analysis"
try: adapter.generate(pleias)
except RuntimeError as exc: assert "did not generate a final answer" in str(exc)
else: raise AssertionError("reasoning trace accepted as answer")
pleias.rag_sources = ()
mock.tokenizer_.hf_tokenizer.output = "improve this answer | Your Answer | up vote"
try: adapter.generate(pleias)
except RuntimeError as exc: assert "web-text continuation" in str(exc)
else: raise AssertionError("forum continuation accepted as answer")
mock.tokenizer_.hf_tokenizer.output = "Hello!"
assert adapter.generate(pleias) == "Hello!"
# The native acceptance failure: RAG disabled, but the model emits a
# source-reference wrapper anyway. A direct answer has no source contract.
pleias.conversation_mode = "direct"
pleias.rag_query = "When is your birthday?"
pleias.system_prompt = "You are Cinter, a friendly AI ambassador."
pleias.conversation_history = ("user: Hello", "assistant: Nice to meet you!")
formatted = adapter._format_prompt(pleias)
assert formatted.startswith("<|query_start|>You are Cinter")
assert "Nice to meet you!" in formatted and "Current message: When is your birthday?" in formatted
assert "Stay on the current topic; explain in detail when helpful" in formatted
assert "<|source_start|>" not in formatted and formatted.endswith("<|answer_start|>")
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|><ref name="<|source_id|>1">I don’t know my birthday yet.</ref>'
assert adapter.generate(pleias) == "I don’t know my birthday yet."
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|><ref name="<|source_id|>1">I don’t know my birthday yet.'
assert adapter.generate(pleias) == "I don’t know my birthday yet."
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|>Hello! <|source_id|>2'
assert adapter.generate(pleias) == "Hello!"
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|>Hello! <|draft_start|>Unfinished unrelated continuation'
assert adapter.generate(pleias) == "Hello!"
# An answer without a repeated answer_start is valid: the prompt already opened it.
mock.tokenizer_.hf_tokenizer.output = 'A detailed, relevant answer. ' * 100
assert adapter.generate(pleias) == ('A detailed, relevant answer. ' * 100).strip()
mock.tokenizer_.hf_tokenizer.output = 'Hello! <|draft_start|>Unfinished unrelated continuation'
assert adapter.generate(pleias) == 'Hello!'
mock.tokenizer_.hf_tokenizer.output = '<|draft_start|>unfinished analysis'
try: adapter.generate(pleias)
except RuntimeError: pass
else: raise AssertionError('reasoning trace displayed as direct response')
# The same unsupported reference remains invalid on an actual grounded turn.
pleias.conversation_mode = "grounded"
pleias.rag_sources = ("Cinter is an assistant.",)
formatted = adapter._format_prompt(pleias)
assert "Respond in friendly, natural conversation" in formatted
assert "<|source_start|><|source_id|>1 Cinter is an assistant.<|source_end|>" in formatted
assert formatted.endswith("<|language_start|>")
mock.tokenizer_.hf_tokenizer.output = '<|answer_start|><ref name="<|source_id|>9">Missing source</ref>'
try: adapter.generate(pleias)
except RuntimeError as exc: assert "source that was not supplied" in str(exc)
else: raise AssertionError("invented grounded source accepted")
pleias.rag_sources = ()
try: adapter.generate(pleias)
except RuntimeError as exc: assert "source that was not supplied" in str(exc)
else: raise AssertionError("missing grounded source accepted")
class VocabModel:
    def n_vocab(self): return 2
    def token_get_text(self, index): return ["foo", "bar"][index]
llama = types.SimpleNamespace(_model=VocabModel())
runtime.CinterGGUFTextRuntime._validate_pleias_vocab(llama, {"foo": 0, "bar": 1})
try:
    runtime.CinterGGUFTextRuntime._validate_pleias_vocab(llama, {"bar": 0, "foo": 1})
except ValueError:
    pass
else:
    raise AssertionError("incompatible Pleias vocab accepted")
model = root / "model.gguf"
request = runtime.CinterTextRequest(prompt="hello", model_path=str(model))
loader_calls = []
class Loader:
    def __init__(self, **kwargs):
        loader_calls.append(kwargs)
        assert kwargs["verbose"] is True
        raise ValueError("native fixture: incompatible tensor")
module = types.ModuleType("llama_cpp")
module.Llama = Loader
sys.modules[module.__name__] = module
runtime.has_nvidia_gpu = lambda: False
model.write_bytes(b"invalid")
try:
    runtime.CinterGGUFTextRuntime()._load_llama(request)
except ValueError as exc:
    assert "Invalid GGUF header" in str(exc)
else:
    raise AssertionError("invalid file was accepted")
assert not loader_calls
model.write_bytes(b"GGUF" + (3).to_bytes(4, "little") + b"fixture")
try:
    runtime.CinterGGUFTextRuntime()._load_llama(request)
except ValueError as exc:
    assert str(exc) == "native fixture: incompatible tensor"
else:
    raise AssertionError("native failure was suppressed")
assert len(loader_calls) == 1
assert not runtime.CinterRuntimeCache.text_models
import json, hashlib
receipt = model.parent / 'cinterforge-model.json'
receipt.write_text(json.dumps(dict(builtin_owner='Cinter', filename=model.name,
    size=model.stat().st_size, sha256='0'*64)))
try:
    runtime.CinterGGUFTextRuntime()._load_llama(request)
except ValueError as exc:
    assert 'SHA-256 mismatch' in str(exc)
else:
    raise AssertionError('corrupt built-in receipt accepted')
assert len(loader_calls) == 1
receipt.write_text(json.dumps(dict(builtin_owner='Cinter', filename=model.name,
    size=model.stat().st_size, sha256=hashlib.sha256(model.read_bytes()).hexdigest())))
try:
    runtime.CinterGGUFTextRuntime()._load_llama(request)
except ValueError as exc:
    assert str(exc) == 'native fixture: incompatible tensor'
else:
    raise AssertionError('native failure was suppressed')
assert len(loader_calls) == 2
# Exercise the native diagnostic callback and restoration, not just a
# constructor throwing the final generic error.
callbacks = []
logger = types.ModuleType('llama_cpp._logger')
logger.llama_log_callback = lambda level, text, data: None
sys.modules[logger.__name__] = logger
module.llama_log_callback = lambda fn: fn
module.llama_log_set = lambda fn, data: callbacks.append(fn)
def failing(**kwargs):
    callbacks[-1](3, b'unknown tokenizer pre-type fixture', None)
    raise ValueError('Failed to load model from file')
try:
    runtime.CinterGGUFTextRuntime._load_native_with_diagnostics(failing, {})
except RuntimeError as exc:
    assert 'unknown tokenizer pre-type fixture' in str(exc)
else:
    raise AssertionError('native diagnostic was lost')
assert callbacks[-1] is logger.llama_log_callback
assert len(callbacks) == 2
'''
    run = subprocess.run([os.environ.get('PYTHON', 'python3'), '-c', script,
                          str(REPO.parent / 'CinterForgeServer'), str(tmp_path)],
                         capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr
    assert 'GGUF version=3' in run.stdout
    assert 'native fixture: incompatible tensor' in run.stdout


def test_portable_conversation_asset_and_direct_llm(tmp_path):
    # Exercise the real v3 JSON reader with decoded payload blocks at the EXIF
    # boundary, and the real CinterBrain with only model inference mocked.
    script = r'''
import ast, asyncio, json, os, sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
source = Path(sys.argv[1]) / 'cf/io/CinterUCI.py'
module = ast.parse(source.read_text())
names = {'_decode_embedded_json_block', '_v3_asset_manifest_from_blocks', '_parse_embedded_json_blobs_from_card'}
reader = ast.Module(body=[n for n in module.body if isinstance(n, ast.FunctionDef) and n.name in names], type_ignores=[])
conv = {'uci':'fixture','card_type':'CONV','conversation':{'messages':[{'role':'user','text':'Hello'}]}}
assets = {'format':'cinterforge.payload.assets','assets':[
    {'role':'card_json','mime':'application/json','path':'json/card_json.json','block':2},
    {'role':'conversation-json','mime':'application/json','path':'conversation/fixture.card.json','block':3}]}
blocks = [b'{}', json.dumps(assets).encode(), b'{"uci":"fixture"}', json.dumps(conv).encode()]
ns = {'json':json,'os':os,'print_log':print,'_read_embedded_payload_blocks_from_card':lambda path:(blocks,3)}
exec(compile(reader,str(source),'exec'),ns)
blobs = ns['_parse_embedded_json_blobs_from_card']('fixture.jpg')
assert blobs['conversation_json'] == conv
uci = types.ModuleType('cf.io.CinterUCI')
uci.UCI = object
uci.writeEXIF = lambda *args: None
uci.get_embedded_asset_from_card = lambda *args: None
uci.get_cached_embedded_json_blobs = lambda *args: blobs
sys.modules[uci.__name__] = uci
from cf.ai import CinterBrain as brain
assert brain._embedded_conversation_data('fixture.jpg') == conv
cards = Path(sys.argv[2]) / 'Cards'
working = Path(sys.argv[2]) / 'WorkingJson'
working.mkdir()
imported = cards / 'CONV' / 'imported'
imported.mkdir(parents=True)
card_uci = 'TEST01CONV20261218CINTER#1en'
draft_uci = 'TEST01CONV20261218CINTER#2en'
(imported / (card_uci + '.jpg')).write_bytes(b'fixture')
originals = (brain.cinterforgeCardsPath, brain._local_conv_user_folder, brain.conversations_dir)
brain.cinterforgeCardsPath = lambda: str(cards)
brain._local_conv_user_folder = lambda: 'Local (TEST01)'
brain.conversations_dir = lambda: str(working)
Path(brain.conversation_json_path(draft_uci)).write_text(json.dumps({**conv, 'uci': draft_uci, 'conv_type':'CONV-CINTER'}))
rows = {row['uci']: row for row in brain.list_conversations()}
assert rows[card_uci]['card_uri'] == '/user?/Cards/CONV/imported/TEST01CONV20261218CINTER%231en.jpg', rows
assert rows[draft_uci]['draft'] and not rows[draft_uci]['thumbnail_uri'], rows
assert brain.load_conversation(card_uci)['draft'] is False
brain.cinterforgeCardStoragePathForUCI = lambda uci: str(imported)
assert brain.load_conversation(draft_uci)['draft'] is True
brain.cinterforgeCardsPath, brain._local_conv_user_folder, brain.conversations_dir = originals
brain._apply_text_model_contract = lambda *args: None
calls = []
async def generate(prompt, cinter, user, **kwargs):
    calls.append(prompt)
    assert kwargs.get("rag_query") in ("What is your name?", "Explain how AI works")
    assert kwargs.get("conversation_mode") == "direct"
    assert "CinterForge's friendly AI ambassador" in kwargs.get("system_prompt", "")
    assert "Talk naturally" in kwargs.get("system_prompt", "")
    assert "as much detail as the current question warrants" in kwargs["system_prompt"]
    return 'Model response'
brain.processPromptText = generate
brain.save_conversation = lambda conv, **kwargs: conv
brain._conversation_summary = lambda conv: {}
async def run():
    events=[]
    async def emit(evt): events.append(evt)
    owner=types.SimpleNamespace(form={})
    result=await brain.handle_chat_stream(owner, {'prompt':'What is your name?', 'conv_type':'CONV-CINTER','response_mode':'llm','rag_enabled':'0'},emit)
    assert len(calls)==1 and 'What is your name?' in calls[0]
    assert any(e.get('answer_kind')=='llm' and e.get('text')=='Model response' for e in events)
    assert result['conversation']['messages'][-1]['answer_kind']=='llm'
    assert result['model']['response_mode']=='llm' and result['rag']['enabled'] is False
    events.clear()
    calls.clear()
    result=await brain.handle_chat_stream(owner, {'prompt':'Explain how AI works', 'conv_type':'CONV-CINTER','response_mode':'auto','rag_enabled':'0'},emit)
    assert len(calls)==1 and 'Explain how AI works' in calls[0]
    assert any(e.get('answer_kind')=='llm' and e.get('text')=='Model response' for e in events)
    assert result['rag']['enabled'] is False
    async def failed(*args,**kwargs): raise RuntimeError('model failed')
    brain.processPromptText=failed
    try: await brain.handle_chat_stream(owner, {'prompt':'Hello','conv_type':'CONV-CINTER','response_mode':'llm','rag_enabled':'0'},emit)
    except RuntimeError as exc: assert str(exc)=='model failed'
    else: raise AssertionError('model failure hidden by fallback')
asyncio.run(run())
# Exercise the actual Speak request boundary and preserve ordinary dialogue.
from cf.ai import CinterSpeak as speak
async def conversational_model(request, *args):
    assert request.conversation_mode == 'direct'
    assert request.conversation_history == ('user: Hello',)
    assert request.rag_query == 'Tell me a joke' and not request.rag_sources
    assert 'friendly' in request.system_prompt
    return 'I said, "Hello!"'
speak._generate_text_for_request = conversational_model
speak.cinterforgeDLCAssetPath = lambda path: path
owner = types.SimpleNamespace(form={'llm_model_runtime':'gguf','llm_model_path':'Pleias-RAG-1B-Q4_K_M.gguf'})
reply = asyncio.run(speak.processPromptText('Tell me a joke', owner, 'local',
    system_prompt='You are a friendly assistant.', be_silent=True, rag_query='Tell me a joke',
    conversation_mode='direct', conversation_history=('user: Hello',)))
assert reply == 'I said, "Hello!"'
assert speak._clean_helper_output('Neon ruins, shattered towers, blue fog', 'prompt') == 'Neon ruins, shattered towers, blue fog'
assert speak._clean_helper_output('Neon Ruins', 'title') == 'Neon Ruins'
for text, kind in [('Please write an image prompt for the theme Cyber Ruins', 'prompt'),
                   ('I understand you are concerned about proper use','title'),
                   ('Use only one visual phrase. ' * 20, 'prompt')]:
    try: speak._clean_helper_output(text, kind)
    except ValueError: pass
    else: raise AssertionError('Invalid generated text accepted')
# Real Diffusers adapter with the pipeline itself doubled; no model download.
from cf.ai import CinterAIRuntime as runtime
class Pipeline:
    def __init__(self): self.calls=[]
    def __call__(self, **kwargs):
        self.calls.append(kwargs)
        assert 'match_amount' not in kwargs
        return types.SimpleNamespace(images=['image'])
pipe=Pipeline()
adapter=runtime.CinterDiffusersImageRuntime()
adapter._load_pipeline_pair=lambda request: (pipe, None)
adapter._apply_loras=lambda *args: {'entries':[], 'missing':[]}
adapter._generator=lambda request: 'generator'
for slider, expected in [(0,1.0),(60,7.6),(100,12.0)]:
    req=runtime.CinterImageRequest(prompt='robot',steps=31,match_amount=runtime.normalize_match_amount(slider))
    assert adapter.generate(req)=='image'
    assert abs(pipe.calls[-1]['guidance_scale']-expected)<1e-8
assert len(pipe.calls)==3 and all(c['num_inference_steps']==31 for c in pipe.calls)
'''
    run = subprocess.run([os.environ.get('PYTHON', 'python3'), '-c', script,
                          str(REPO.parent / 'CinterForgeServer'), str(tmp_path)], capture_output=True, text=True)
    assert run.returncode == 0, run.stdout + run.stderr


@pytest.mark.parametrize('scenario', ['synced', 'missing', 'bad_manifest', 'missing_png', 'symlink'])
def test_games_report_reads_native_synced_assets(tmp_path, monkeypatch, scenario):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeHTTPRoutes as routes, CinterForgeSessions as sessions
    from runtime import CinterForgeDevTools as tools
    native = tmp_path / 'Native'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    monkeypatch.setenv('CINTERFORGE_ASSETS_ROOT', str(tmp_path / 'OldAssets'))
    monkeypatch.setattr(tools, '_devtools_builds_root', lambda: pytest.fail('Games Report must not require DevTools'))
    catalog = sessions._mac_catalog()
    assert len(catalog) == 61
    library = native / 'Assets' / 'GameIcons'
    server = SimpleNamespace(mutable_builds=tmp_path / 'Builds')
    if scenario == 'missing':
        with pytest.raises(FileNotFoundError, match='Missing GameIcons manifest'):
            routes._mac_games_report_icons(server, catalog)
        assert not native.exists()
        return
    library.mkdir(parents=True)
    entries = []
    expected = {}
    for command, game in catalog.items():
        folder = 'System71' if game['guest_os'] == '7.1' else 'MacOS76'
        relative = f'{folder}/{command}.png'
        image = library / relative
        image.parent.mkdir(exist_ok=True)
        # Synthetic bytes are a test-only routing fixture, never shipped icons.
        image.write_bytes(b'\x89PNG\r\n\x1a\nfixture')
        entries.append({'host_command': command, 'os': game['guest_os'], 'status': 'extracted', 'file': relative})
        expected[command] = relative
    manifest = library / 'manifest.json'
    manifest.write_text(json.dumps({'games': entries}))
    if scenario == 'bad_manifest':
        manifest.write_text('{}')
        with pytest.raises(ValueError, match='Invalid GameIcons manifest'):
            routes._mac_games_report_icons(server, catalog)
        return
    if scenario in ('missing_png', 'symlink'):
        command, relative = next(iter(expected.items()))
        (library / relative).unlink()
        if scenario == 'symlink':
            outside = tmp_path / 'outside.png'
            outside.write_bytes(b'private')
            (library / relative).symlink_to(outside)
        del expected[command]
    assert routes._mac_games_report_icons(server, catalog) == expected


def test_cinter_native_story_catalog_and_autosave(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeState as fiction
    root = tmp_path / 'Native'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(root))
    project = root / 'Projects/STORY-Example/Story'
    project.mkdir(parents=True)
    (project / 'example.z3').write_bytes(b'\x03fixture')
    external = root / 'InteractiveFiction/Titles/title'
    external.mkdir(parents=True)
    (external / 'title.z5').write_bytes(b'\x05fixture')
    catalog = {'title': {'title': 'Installed title', 'file': 'title.z5'},
               'absent': {'title': 'Not installed', 'file': 'absent.z5'},
               'example': {'title':'Project', 'file':'example.z3', 'project':'STORY-Example',
                           'project_root':str(project.parent)}}
    server = SimpleNamespace(code_workspace=SimpleNamespace(story_catalog=lambda: catalog), bedrock=None)
    rows = fiction._if_installed_catalog(server)
    assert [row['id'] for row in rows] == ['title', 'example']
    assert [row['category'] for row in rows] == ['Installed Titles', 'Projects']
    assert fiction._if_story(server, 'example') == b'\x03fixture'
    initial = fiction._if_load_save(server, 'example')
    assert initial['found'] is False
    data = dict(schema='cinterforge.conv.if.v1', card_type='CONV', story='example',
                story_sha256=initial['story_sha256'], vm_state={'schema':'cinterforge.if.quetzal.v1'})
    fiction._if_store_save(server, 'example', data)
    assert fiction._if_load_save(server, 'example')['save'] == data
    assert fiction._if_installed_catalog(server)[1]['has_autosave'] is True
    assert not (tmp_path / 'Builds').exists()
    with pytest.raises(ValueError, match='fingerprint'):
        fiction._if_store_save(server, 'example', dict(data, story_sha256='wrong'))



def test_staged_host_scripts_use_authored_variants(tmp_path):
    import shutil
    source = tmp_path / 'CinterForgeServer'
    source.mkdir()
    (source / 'CinterCore.py').write_text('# fixture')
    for folder in ('cf', 'ServerSDK'):
        (source / folder).mkdir()
    plugins = REPO.parent / 'CinterForgePlugins'
    # Actual authored scripts, not stubs or code extracted from Cards.
    for script in (plugins / 'Assistants').glob('*/PluginCode/*.js'):
        target = tmp_path / 'CinterForgePlugins' / script.relative_to(plugins)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(script, target)
    for member in STAGE.MODEL_ACQUISITION_FILES:
        target = tmp_path / 'CinterForgePlugins' / member
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(plugins / member, target)
    staged = tmp_path / 'Application'
    STAGE.stage_card_application(source, staged)
    resolver = load_module('scripts', REPO.parent / 'CinterForgeServer/cf/io/CinterPluginScripts.py')
    root = staged / 'PluginCode'
    silver = resolver.resolve_host_script(root, 'AICTRL-Full-Silver')
    assert silver.name == 'AICTRL-Full.js'
    assert 'RegisterCinterForgePlugin("AICTRL-Full-Silver"' in silver.read_text()
    for template, script in [('UCREG-MAGIC', 'UCREG-SCRY'), ('UCREG-POKEMON', 'UCREG-PTCG'), ('UCREG-YUGIOH', 'UCREG-YGDB')]:
        selected = resolver.resolve_host_script(root, template)
        assert selected.name == script + '.js'
        assert f'RegisterCinterForgePlugin("{template}"' in selected.read_text()
    # Cold start with a concrete authored SVG variant, not a preloaded family.
    for template in ('EXPERIENCE-TCG-Food', 'EXPERIENCE-TCG-Land',
                     'EXPERIENCE-TCG-Vehicle', 'EXPERIENCE-TCG-Item', 'EXPERIENCE-TCG-Warrarior'):
        selected = resolver.resolve_host_script(root, template)
        assert selected.name == 'EXPERIENCE-TCG.js'
        assert 'RegisterCinterForgePlugin("EXPERIENCE-TCG"' in selected.read_text()
    # An exact variant implementation wins over a family implementation.
    exact = root / 'EXPERIENCE-TCG-Food.js'
    exact.write_text('// exact variant fixture')
    assert resolver.resolve_host_script(root, 'EXPERIENCE-TCG-Food') == exact
    exact.unlink()
    exact.symlink_to(root / 'EXPERIENCE-TCG.js')
    with pytest.raises(FileNotFoundError, match='Unsafe staged host script'):
        resolver.resolve_host_script(root, 'EXPERIENCE-TCG-Food')
    with pytest.raises(ValueError):
        resolver.resolve_host_script(root, '../CinterCore')
    with pytest.raises(FileNotFoundError):
        resolver.resolve_host_script(root, 'Missing')


def test_native_if_catalog_includes_canonical_projects(tmp_path, monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeState as fiction, CinterForgeServerResources as resources
    native = tmp_path / 'Native'
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native))
    monkeypatch.delenv('CINTERFORGE_PROJECTS_ROOT', raising=False)
    # Real external title manifest; canonical Project binaries take precedence
    # over an extra compiled source binary within the same Story directory.
    titles = tmp_path / 'titles.json'
    titles.write_text(json.dumps({'schema':'cinterforge.terminal.external-if-titles.v1',
        'titles':[{'title':str(i), 'file':f'external{i}.z3'} for i in range(16)]}))
    monkeypatch.setattr(resources, 'if_titles', lambda: titles)
    story = native / 'Projects/STORY-Example/Story'
    story.mkdir(parents=True)
    (story / 'story.z3').write_bytes(b'\x03fixture')
    (story / 'old.z3').write_bytes(b'\x03older')
    host_storage = tmp_path / 'HostResources'
    catalog = fiction._if_catalog(host_storage)
    assert catalog['story-example']['file'] == 'story.z3'
    assert catalog['story-example']['project_root'] == str(story.parent)
    assert fiction._if_installed_catalog(SimpleNamespace(mutable_builds=host_storage))[0]['id'] == 'story-example'


def test_identifire_dev_registry_separate_owner(tmp_path, monkeypatch):
    import sys
    import zipfile
    from types import ModuleType
    root = tmp_path / 'Builds'
    archive = root / 'Registry/Output/zips/WIZCST.zip'
    archive.parent.mkdir(parents=True)
    with zipfile.ZipFile(archive, 'w') as z:
        z.writestr('WIZCST/Cards.csv', 'uci,name\nfixture,Sol Ring\n')
    stub = ModuleType('cf.io.CinterFileIO')
    stub.cinterforgeInstallStorageRootPath = lambda: str(root)
    monkeypatch.setitem(sys.modules, 'cf.io.CinterFileIO', stub)
    module = load_module('identifire_dev_registry', REPO.parent / 'CinterForgeServer/cf/io/CinterIdentifire.py')
    monkeypatch.setenv('CINTERFORGE_DESKTOP_APP_ROOT', str(tmp_path))
    monkeypatch.setenv('CINTERFORGE_BUILD_MODE', 'Debug')
    assert module.developer_registry_archive('WIZCST') == archive
    with pytest.raises(ValueError, match='Unknown'):
        module.developer_registry_archive('../WIZCST')
    with pytest.raises(FileNotFoundError, match='Missing prepared UCReg archive'):
        module.developer_registry_archive('POKEMN')
    monkeypatch.setenv('CINTERFORGE_BUILD_MODE', 'Release')
    with pytest.raises(PermissionError):
        module.developer_registry_archive('WIZCST')


@pytest.fixture
def media_glb_library(tmp_path, monkeypatch):
    """A real self-contained triangle GLB; use the original asset writer."""
    import struct
    import threading
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.assets import CinterForgeAssetOriginal as original
    root = tmp_path / 'Assets'
    monkeypatch.setenv('CINTERFORGE_ASSETS_ROOT', str(root))
    monkeypatch.setenv('CINTERFORGE_ROOT', str(tmp_path))
    server = SimpleNamespace(mutable_builds=tmp_path / 'Builds', asset_actions_lock=threading.RLock())
    document = {'asset': {'version': '2.0'}, 'scene': 0, 'scenes': [{'nodes': [0]}],
                'nodes': [{'mesh': 0}], 'meshes': [{'primitives': [{'attributes': {'POSITION': 0}}]}],
                'buffers': [{'byteLength': 36}], 'bufferViews': [{'buffer': 0, 'byteLength': 36}],
                'accessors': [{'bufferView': 0, 'componentType': 5126, 'count': 3,
                               'type': 'VEC3', 'min': [0, 0, 0], 'max': [1, 1, 0]}]}
    payload = json.dumps(document).encode()
    payload += b' ' * (-len(payload) % 4)
    vertices = struct.pack('<9f', 0,0,0, 1,0,0, 0,1,0)
    chunks = struct.pack('<I4s', len(payload), b'JSON') + payload + struct.pack('<I4s', len(vertices), b'BIN\0') + vertices
    source = tmp_path / 'triangle.glb'
    source.write_bytes(struct.pack('<4sII', b'glTF', 2, 12+len(chunks)) + chunks)
    return original, server, root, source


def test_media_glb_canonical_import_and_repeat(media_glb_library):
    original, server, root, source = media_glb_library
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    assert original.authoring_command(server, {'operation': 'find-imported-glb', 'sha256': digest})['ucis'] == []
    result = original.import_model(server, source)
    assert not result['existing']
    resolved = original.existing_uci(server, result['uci'])
    assert (root / resolved['solid_model']).read_bytes() == source.read_bytes()
    assert resolved['manifest']['versions'][0]['provider'] == 'Local'
    assert original.authoring_command(server, {'operation': 'find-imported-glb', 'sha256': digest})['ucis'] == [result['uci']]
    renamed = source.with_name('renamed.glb')
    renamed.write_bytes(source.read_bytes())
    repeat = original.import_model(server, renamed)
    assert repeat['existing'] and repeat['uci'] == result['uci']
    assert len(list(root.rglob('manifest.json'))) == 1
    assert not list(root.parent.glob('AssetImport-*'))
    (root / resolved['solid_model']).write_bytes(b'changed')
    with pytest.raises(RuntimeError, match='missing, unsafe or changed'):
        original.authoring_command(server, {'operation': 'find-imported-glb', 'sha256': digest})


def test_media_glb_import_writer_failure_is_atomic(media_glb_library, monkeypatch):
    original, server, root, source = media_glb_library
    with original.library(server) as api:
        save = api.save_version
        def fail_after_write(**kwargs):
            save(**kwargs)
            raise RuntimeError('writer failure')
        monkeypatch.setattr(api, 'save_version', fail_after_write)
    with pytest.raises(RuntimeError, match='writer failure'):
        original.import_model(server, source)
    assert not list(root.rglob('manifest.json'))
    assert not list(root.parent.glob('AssetImport-*'))


def test_media_glb_rejects_truncated_source(media_glb_library):
    original, server, root, source = media_glb_library
    source.write_bytes(source.read_bytes()[:-1])
    with pytest.raises(ValueError, match='complete GLB'):
        original.import_model(server, source)
    assert not root.exists()


def test_media_glb_experience_descriptor(media_glb_library):
    from urllib.parse import unquote
    original, server, root, source = media_glb_library
    uci = original.import_model(server, source)['uci']
    model = original.authoring_command(server, {'operation': 'experience-model', 'uci': uci})['model']
    assert model['uci'] == uci
    assert model['sha256'] == hashlib.sha256(source.read_bytes()).hexdigest()
    assert model['size'] == source.stat().st_size
    prefix = '/assets-library/SVG/Assets/'
    assert model['url'].startswith(prefix) and '#' not in model['url']
    assert (root / unquote(model['url'][len(prefix):])).read_bytes() == source.read_bytes()
    assert model['provenance']['provider'] == 'Local'
    assert model['provenance']['license'] == ''
    with pytest.raises(ValueError, match='canonical'):
        original.authoring_command(server, {'operation': 'experience-model', 'uci': '../triangle.glb'})
    resolved = original.existing_uci(server, uci)
    folder = root / resolved['folder']
    # A migrated Solid GLTF is not a portable single-file GLB; the original
    # recorded GLB remains usable. Do not synthesize a new asset identity.
    with original.library(server) as api:
        manifest = api._load_manifest(folder)
        manifest['representations']['solid']['model'] = 'solid.gltf'
        api._write_manifest(folder, manifest)
    assert original.authoring_command(server, {'operation': 'experience-model', 'uci': uci})['model'] == model
    with original.library(server) as api:
        manifest['versions'][0]['provider'] = 'Mixamo'
        api._write_manifest(folder, manifest)
    with pytest.raises(ValueError, match='Mixamo'):
        original.authoring_command(server, {'operation': 'experience-model', 'uci': uci})
    with original.library(server) as api:
        manifest['versions'][0]['provider'] = 'Local'
        api._write_manifest(folder, manifest)
    target = root / unquote(model['url'][len(prefix):])
    raw = bytearray(target.read_bytes())
    raw[-1] ^= 1
    target.write_bytes(raw)
    with pytest.raises(RuntimeError, match='recorded hash'):
        original.authoring_command(server, {'operation': 'experience-model', 'uci': uci})


def test_media_glb_experience_forge_payload(media_glb_library):
    """Exercise actual plugin, Forge save builder and v3 decoder in Node.

    Transport is a fixture backed by the original native library. The v3
    payload tests reopening/resaving, not the JPEG compositor or writer.
    """
    import shutil
    import base64
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js not installed')
    original, server, root, source = media_glb_library
    uci = original.import_model(server, source)['uci']
    model = original.authoring_command(server, {'operation': 'experience-model', 'uci': uci})['model']
    fixture = {'model': model, 'listing': original.authoring_command(server, {'operation': 'saved-list'}),
               'bytes': base64.b64encode(source.read_bytes()).decode('ascii'),
               'files': [str(WEBAPP / 'static/Code/Cinter/Document/CinterCardIO.js'),
                         str(WEBAPP / 'static/Code/Workspaces/Forge/Forge.js'),
                         str(REPO.parent / 'CinterForgePlugins/Assistants/Creative Suite/PluginCode/EXPERIENCE-TCG.js')]}
    script = r'''
        const fs = require('node:fs'), vm = require('node:vm');
        const fixture = JSON.parse(fs.readFileSync(0, 'utf8'));
        globalThis.window = globalThis;
        window.location = {origin:'http://127.0.0.1:20300'};
        window.CINTERFORGE_DESKTOP_HOST = true;
        globalThis.crypto = require('node:crypto').webcrypto;
        globalThis.CinterCompositor = function () { this.initialize = () => {}; };
        globalThis.Cinter = {gDesktopDevelopmentAccess: true,
            RegisterCinterForgePlugin(name, plugin) { this.plugin = plugin; },
            RegisterForgeSessionType() {}, GetCinterForgePlugin() { return this.plugin; }};
        let reads=0;
        globalThis.fetch = async (url, options) => {
            if (url === '/assets/command') {
                const request=JSON.parse(options.body);
                if(request.operation==='saved-list') return {ok:true,json:async()=>fixture.listing};
                if(request.operation==='experience-model' && request.uci===fixture.model.uci)
                    return {ok:true,json:async()=>({ok:true,model:fixture.model})};
            }
            if(url===window.location.origin+fixture.model.url) {
                reads++;
                return {ok:true,blob:async()=>new Blob([Buffer.from(fixture.bytes,'base64')])};
            }
            throw new Error('unexpected request '+url);
        };
        for(const file of fixture.files) vm.runInThisContext(fs.readFileSync(file,'utf8'),{filename:file});
        const forge=new ForgeWorkspace(); forge.gCinter=Cinter;
        Cinter.gCurrentControlCard={metadata:{template_name:'EXPERIENCE-TCG-Food',title:'Triangle'}};
        (async()=>{
            const expected=fixture.model;
            const models=await Cinter.plugin.ListLibraryModels();
            if(models.length!==1 || models[0].uci!==expected.uci) throw Error('canonical picker inventory');
            await Cinter.plugin.AddLibraryModel(forge,Cinter.gCurrentControlCard,expected.uci);
            if(reads!==1) throw Error('model read count');

            function check(ok, message) { if (!ok) throw new Error(message); }
            const plugin = Cinter.plugin, card = Cinter.gCurrentControlCard;
            const meta = card.metadata, def = meta.experience_payload_assets[0];
            check(def.id === expected.uci && def.metadata.sha256 === expected.sha256, 'canonical identity');
            check(!def.url && !def.blob && def.metadata.provider === 'Local', 'portable metadata and provenance');
            let assets = await forge.BuildCardAssetsForSave({metadata:meta});
            const saved = assets.find(a => a.role === 'experience-model');
            check(saved && saved.blob.size === expected.size, 'real model save bytes');
            let rejected = false;
            try { await plugin.AddLibraryModel(forge, card, expected.uci); } catch (error) { rejected = /already/.test(error.message); }
            check(rejected && meta.experience_payload_assets.length === 1, 'duplicate rejected');
            // In-flight I/O must not commit a model to a stale card or picker.
            const stale={metadata:{template_name:'EXPERIENCE-TCG-Food'}};
            Cinter.gCurrentControlCard=stale;
            rejected=false;
            try { await plugin.AddLibraryModel(forge,stale,expected.uci,()=>false); }
            catch(error) { rejected=/Active Card changed/.test(error.message); }
            check(rejected && !stale.metadata.experience_payload_assets,'stale picker rejected');
            Cinter.gCurrentControlCard=card;
            // Build a v3 fixture with actual model bytes and save manifest.
            const {blob, ...entry} = saved;
            const encoder = new TextEncoder();
            const blocks = [encoder.encode(JSON.stringify(meta)), encoder.encode(JSON.stringify({format:'cinterforge.payload.assets',version:3,assets:[{...entry,block:2}]})),new Uint8Array(await blob.arrayBuffer())];
            const table = (blocks.length+1)*8, first = 28+table;
            const bytes = new Uint8Array(first+blocks.reduce((n,b)=>n+b.length,0));
            bytes.set(encoder.encode('04200420')); const view = new DataView(bytes.buffer);
            view.setUint32(8,28,true); view.setUint32(12,3,true); view.setUint32(24,table,true);
            let offset=first; blocks.forEach((b,i)=>{view.setBigUint64(28+i*8,BigInt(offset),true); bytes.set(b,offset); offset+=b.length;});
            view.setBigUint64(28+blocks.length*8,BigInt(offset),true);
            const io=new CinterCardIO(Cinter);
            const reopened=await new Promise(resolve=>io.ExtractCinterCardParts(bytes,{width:1,height:1},resolve));
            reopened.metadata=JSON.parse(reopened.json_string);
            Cinter.gCurrentControlCard=reopened;
            // No library/network access on reopen/re-save, even if the original is gone.
            globalThis.fetch = () => { throw new Error('Unexpected network read on re-save'); };
            assets=await forge.BuildCardAssetsForSave({metadata:reopened.metadata});
            const model=assets.find(a=>a.role==='experience-model');
            check(model && model.blob.size===expected.size, 'reopened model saved from embedded bytes');
            await plugin.VerifyLibraryModelBlob(model.blob,expected.sha256,expected.size);
            const tampered = {...def,metadata:{...def.metadata,sha256:'0'.repeat(64)}};
            rejected=false; try { await plugin.ResolveLibraryModelBlob(reopened,tampered); } catch(error) { rejected=/SHA-256/.test(error.message); }
            check(rejected,'tampered embedded metadata rejected');
            check(plugin.RemovePayloadAsset(def,reopened,forge), 'remove');
            assets=await forge.BuildCardAssetsForSave({metadata:reopened.metadata});
            check(!assets.some(a=>a.role==='experience-model'),'removed model not saved');
        })().catch(error=>{console.error(error);process.exitCode=1;});
    '''
    result = subprocess.run([node, '-e', script], input=json.dumps(fixture), text=True,
                            capture_output=True, timeout=30)
    assert result.returncode == 0, result.stdout + result.stderr


def test_desktop_close_returns_to_last_workspace():
    """Actual native navigation adapter; session cleanup is a controlled fixture."""
    import shutil
    node = shutil.which('node')
    if not node:
        pytest.skip('Node.js not installed')
    script = r'''
    const fs=require('fs'),vm=require('vm'),assert=require('assert');
    global.window=global;
    global.CINTERFORGE_DESKTOP_HOST=true;
    global.document={documentElement:{dataset:{}},getElementById:()=>null};
    const home={key:1,kind:'terminal',profileId:'modern',session:{}}, log={key:2,kind:'server'}, viewer={key:3,kind:'asset-view'}, viewer2={key:4,kind:'asset-view'};
    const controls=new Map(),history=[];
    global.Cinter={gCurrentWorkspace:'Terminal',gActiveWorkspaces:['Terminal','Media','Voxel','Collection','Code'],gComponents:{WorkspaceSwitcher:{EnsureControl:(name,id,icon,control)=>controls.set(name,control),RemoveSession:name=>controls.delete(name)}},WorkspaceButtonClicked(name){this.gCurrentWorkspace=name;history.push(name);CinterForgeDesktop.recordWorkspace(name);if(CinterForgeDesktop.isNativeWorkspace(name))return CinterForgeDesktop.select(name);}};
    global.CinterForgeClientState={tabs:[home,log],activeTab:home,activateTab:async function(tab){this.activeTab=tab;CinterForgeDesktop.synchronize();},closeTab:async function(tab){return CinterForgeDesktop.closeWorkspace(tab,async()=>{tab.closed=true;this.tabs=this.tabs.filter(t=>t!==tab);if(this.activeTab===tab)await this.activateTab(log);else CinterForgeDesktop.synchronize();});}};
    vm.runInThisContext(fs.readFileSync(process.argv[1],'utf8'));
    const state=CinterForgeClientState;
    async function open(tab){state.tabs.push(tab);await state.activateTab(tab);}
    (async()=>{
      CinterForgeDesktop.synchronize();
      Cinter.WorkspaceButtonClicked('Media');await open(viewer);
      assert.equal(Cinter.gCurrentWorkspace,'Session-3');
      await controls.get('Session-3').close();assert.equal(Cinter.gCurrentWorkspace,'Media');
      assert.deepEqual(history.slice(-3),['Media','Session-3','Media']);
      Cinter.WorkspaceButtonClicked('Voxel');await open(viewer2);
      Cinter.WorkspaceButtonClicked('Media');CinterForgeDesktop.synchronize(true);assert.equal(Cinter.gCurrentWorkspace,'Session-4');
      Cinter.WorkspaceButtonClicked('Collection');await controls.get('Session-4').close();assert.equal(Cinter.gCurrentWorkspace,'Collection');
      const a={key:5,kind:'asset-view'},b={key:6,kind:'asset-view'};
      await open(a);await open(b);await state.closeTab(b);assert.equal(Cinter.gCurrentWorkspace,'Session-5');
      await state.closeTab(a);assert.equal(Cinter.gCurrentWorkspace,'Collection');
      Cinter.WorkspaceButtonClicked('Voxel');const c={key:7,kind:'asset-view'};await open(c);
      Cinter.gActiveWorkspaces=Cinter.gActiveWorkspaces.filter(n=>n!=='Voxel');await state.closeTab(c);assert.equal(Cinter.gCurrentWorkspace,'Collection');
    })().catch(e=>{console.error(e);process.exitCode=1;});
    '''
    result = subprocess.run([node, '-e', script, str(REPO/'webapp/client/CinterForgeDesktop.js')],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_media_glb_verified_objaverse_attribution(media_glb_library):
    original, server, root, source = media_glb_library
    from runtime.assets import CinterForgeAssetViews as views
    uid = 'a' * 32
    digest = hashlib.sha256(source.read_bytes()).hexdigest()
    receipt = {'state':'ready', 'sha256':digest, 'size':source.stat().st_size,
               'metadata':{'provider':'objaverse','asset_id':uid,'creator':'Artist','license':'by',
                           'source_url':'https://sketchfab.com/models/test','title':'Triangle'}}
    server.converter_service = SimpleNamespace(request=lambda *args: (200,'application/json',json.dumps(receipt).encode(),None))
    provenance = views._verified_objaverse_provenance(server, uid, digest, source.stat().st_size)
    result = original.import_model(server, source, provenance=provenance)
    model = original.authoring_command(server, {'operation':'experience-model','uci':result['uci']})['model']
    assert model['provenance']['provider'] == 'objaverse'
    assert model['provenance']['asset_id'] == uid
    assert model['provenance']['creator'] == 'Artist'
    with pytest.raises(ValueError, match='does not match'):
        views._verified_objaverse_provenance(server, uid, 'b'*64, source.stat().st_size)
    with pytest.raises(ValueError, match='does not match'):
        views._verified_objaverse_provenance(server, uid, digest, source.stat().st_size+1)



def test_development_entitlement_grants(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeCapabilities import DevelopmentEntitlements, test_entitlement_required
    state = DevelopmentEntitlements(True)
    assert not state.permits('code') and not state.snapshot()['test_mode']
    assert state.snapshot()['account_mode'] is True
    assert state.snapshot()['workspace_access'] == 'Account'
    assert state.terminal_play_only()
    assert DevelopmentEntitlements(False).terminal_play_only()
    state.apply('account')
    assert state.terminal_play_only()
    state.apply('full')
    assert not state.terminal_play_only()
    with pytest.raises(ValueError): state.apply('grant', ['code'])
    assert state.apply('reset')['entitlements'] == []
    assert not state.permits('code')
    assert state.apply('grant', ['developer'])['entitlements'] == ['code', 'publisher']
    state.apply('checkout', ['code', 'designer', 'collectors'])
    assert len(state.snapshot()['entitlements']) == 6
    assert state.apply('revoke', ['developer'])['entitlements'] == ['code', 'identifire', 'media', 'vault', 'voxel']
    state.apply('grant', ['studio'])
    assert state.permits('publisher')
    before = state.snapshot()
    with pytest.raises(ValueError): state.apply('checkout', ['code', 'companion'])
    assert state.snapshot() == before
    state.apply('reset')
    class Handler:
        server = SimpleNamespace(development_entitlements=state)
        def _json(self, status, body): self.response = (status, body)
    handler = Handler()
    assert test_entitlement_required(handler, 'media') and handler.response[0] == 403
    state.apply('grant', ['media'])
    assert not test_entitlement_required(handler, 'media')
    assert state.apply('full')['test_mode'] is False and state.permits('code')
    assert not DevelopmentEntitlements(True).snapshot()['test_mode']
    with pytest.raises(PermissionError): DevelopmentEntitlements(False).apply('reset')


@pytest.mark.parametrize('initial_mode,lan,browser_debug', [
    ('developer', True, False),  # Normal native desktop listener.
    (None, True, False),         # Mode determined from source root before service sets env.
    ('developer', False, True),  # Browser debug.
    ('installed', True, False), # Signed/native installed service, even with stale Builds pin.
])
def test_development_entitlement_real_listener(tmp_path, monkeypatch, capsys, initial_mode, lan, browser_debug):
    """Use the actual constructor, HTTP routes and Terminal CLI, not a pre-enabled state double."""
    import threading
    from http.client import HTTPConnection
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime import CinterForgeHTTP as http, CinterForgeSessions as sessions
    from runtime import CinterForgeAuthentication as auth, CinterForgeCapabilities as capabilities
    from runtime import CinterForgeCommands as commands, CinterForgeDiscovery as discovery
    from runtime import CinterForgeSettings as settings
    import runtime
    monkeypatch.setattr(runtime, 'CinterForgeCraftMasterMap', SimpleNamespace(
        __file__=str(REPO / 'webapp/runtime/CinterForgeCraftMasterMap.py'),
        serve_code_zoomify=lambda *_: False, serve_map_asset=lambda *_: False), raising=False)
    builds = tmp_path / 'Builds'
    builds.mkdir()
    native_root = tmp_path / 'CinterForge'
    native_root.mkdir()
    monkeypatch.setenv('CINTERFORGE_ROOT', str(native_root))
    monkeypatch.setenv('CINTER_BUILDS_ROOT', str(builds))
    if initial_mode is None:
        monkeypatch.delenv('CINTER_TERMINAL_RUNTIME_MODE', raising=False)
    else:
        monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', initial_mode)
    if initial_mode == 'installed':
        packaged = native_root / 'Terminal.app/Contents/Resources/Builds'
        packaged.mkdir(parents=True)
        monkeypatch.setattr(settings, 'ASSETS', packaged / 'Python/Host')
        builds = packaged
    monkeypatch.setattr(sessions, 'target_platform', lambda: 'mac')
    monkeypatch.setattr(sessions, '_runtime_logs_root', lambda _: tmp_path / 'Logs')
    monkeypatch.setattr(auth, 'LAN_HTTP_PORT', 0)
    monkeypatch.setattr(capabilities, 'detect', lambda: {'assets': False, 'discord': False})
    monkeypatch.setattr(discovery, 'CinterForgeDiscovery', lambda *_: None)
    def no_bedrock():
        raise RuntimeError('No Bedrock fixture')
    monkeypatch.setattr(sessions, '_load_bedrock_manager', no_bedrock)
    server = http.CinterForgeHTTPServer(builds, lan=lan, browser_debug=browser_debug)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        def request(method='GET', body=None, headers=None, route='/api/dev/entitlements'):
            conn = HTTPConnection('127.0.0.1', server.server_port, timeout=10)
            try:
                conn.request(method, route,
                             body=json.dumps(body) if body is not None else None,
                             headers=headers or {})
                response = conn.getresponse()
                return response.status, json.loads(response.read())
            finally:
                conn.close()
        native_headers = {'Cookie': 'cinter_native=' + server.native_cookie}
        cli_headers = {'X-CPH-Token': server.token, 'X-Cinter-CLI-Token': server.cli_token,
                       'Content-Type': 'application/json'}
        assert request()[0] == 403
        if initial_mode == 'installed':
            assert server.mutable_builds == native_root
            assert not server.development_entitlements.enabled
            assert request(headers=native_headers)[0] == 403
            assert request('POST', {'action': 'reset'}, cli_headers)[0] == 403
            assert request(headers={**native_headers, **cli_headers}, route='/api/status')[1]['terminal_play_only'] is True
            assert request('POST', {}, {**native_headers, **cli_headers}, '/api/terminal/open') == (403, {'error': 'Terminal is in play-only mode'})
            return
        assert server.mutable_builds == builds
        assert server.development_entitlements.enabled
        # Match native startup: the service sets the mode after construction.
        monkeypatch.setenv('CINTER_TERMINAL_RUNTIME_MODE', 'developer')
        monkeypatch.setenv('CINTER_TERMINAL_URL', server.origin)
        monkeypatch.setenv('CINTER_TERMINAL_TOKEN', server.token)
        monkeypatch.setenv('CINTER_TERMINAL_CLI_TOKEN', server.cli_token)
        def run_cli(*args):
            capsys.readouterr()  # Clear startup diagnostics from browser-debug owner.
            assert commands.execute(['entitlements', *args]) == 0
            # Browser debug additionally streams HTTP logs to stdout. The CLI
            # itself prints the same multiline JSON result in every mode.
            output = '\n'.join(line for line in capsys.readouterr().out.splitlines()
                               if ' [Terminal] ' not in line)
            return json.loads(output)
        def publisher_rights(grant=None):
            conn=HTTPConnection('127.0.0.1',server.server_port,timeout=5)
            try:
                conn.request('GET','/_craftmaster_publisher',headers={'X-Cinter-Owner':grant} if grant else {})
                response=conn.getresponse(); return response.status,json.loads(response.read())
            finally: conn.close()
        assert publisher_rights()[0] == 403
        status, initial = request(headers=native_headers)
        assert status == 200 and initial['account_mode'] is True and initial['workspace_access'] == 'Account'
        assert request(headers={**native_headers, **cli_headers}, route='/api/status')[1]['terminal_play_only'] is True
        # No real hosted account in this listener fixture. Verify that startup
        # does not acquire Publisher by virtue of running a development build.
        from runtime import CinterForgeAccountTransport as account_transport
        monkeypatch.setattr(account_transport, 'verified_account_rights', lambda handler: ())
        assert publisher_rights(server.native_grant) == (200,{'allowed':False})
        assert run_cli('full')['workspace_access'] == 'Full'
        assert publisher_rights(server.native_grant) == (200,{'allowed':True})
        assert run_cli('reset')['test_mode'] is True
        assert publisher_rights(server.native_grant) == (200,{'allowed':False})
        assert run_cli('grant','publisher')['entitlements'] == ['publisher']
        assert publisher_rights(server.native_grant) == (200,{'allowed':True})
        assert run_cli('revoke','publisher')['entitlements'] == []
        assert publisher_rights(server.native_grant) == (200,{'allowed':False})
        status, snapshot = request(headers=native_headers)
        assert status == 200 and snapshot['test_mode'] and snapshot['entitlements'] == []
        assert len(run_cli('grant', 'studio')['entitlements']) == 6
        assert len(request(headers=native_headers)[1]['entitlements']) == 6
        # Native checkout must be same-origin, and ordinary browser/HTTP clients
        # may not reset the test grants even on the LAN-capable listener.
        assert request('POST', {'action': 'reset'}, {'Content-Type': 'application/json'})[0] == 403
        assert request('POST', {'action': 'reset'}, {**native_headers,
                       'Content-Type': 'application/json', 'Origin': server.origin})[0] == 403
        assert request('POST', {'action': 'checkout', 'skus': ['code']}, {**native_headers,
                       'Content-Type': 'application/json', 'Origin': 'https://other.invalid'})[0] == 403
        assert run_cli('revoke', 'studio')['entitlements'] == []
        status, snapshot = request('POST', {'action': 'checkout', 'skus': ['designer']},
                                   {**native_headers, 'Content-Type': 'application/json', 'Origin': server.origin})
        assert status == 200 and snapshot['entitlements'] == ['media', 'voxel']
        assert run_cli('full')['workspace_access'] == 'Full'
        assert request(headers=native_headers)[1]['test_mode'] is False
        headers={**native_headers, **cli_headers}
        assert request(headers=headers, route='/api/status')[1]['terminal_play_only'] is False
        assert run_cli('account')['account_mode'] is True
        assert request(headers=headers, route='/api/status')[1]['terminal_play_only'] is True
        for route in ('/api/terminal/open','/api/terminal/input','/api/terminal/poll','/api/terminal/resize'):
            assert request('POST',{},headers,route)==(403,{'error':'Terminal is in play-only mode'})
        assert run_cli('full')['workspace_access']=='Full'
        assert request(headers=headers, route='/api/status')[1]['terminal_play_only'] is False
    finally:
        server.shutdown()
        worker.join(timeout=5)
        server.server_close()
        server.log.close()


def test_development_entitlement_endpoint_authentication(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO / 'webapp'))
    from runtime.CinterForgeCapabilities import DevelopmentEntitlements
    from runtime.CinterForgeHTTPRoutes import CinterForgeHTTPRoutes
    from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
    state = DevelopmentEntitlements(True)
    owner = SimpleNamespace(development_entitlements=state, server_port=20300,
                            cli_token='private-cli', token='private-api', native_cookie='native-cookie')
    class Request(CinterForgeHTTPRoutes, CinterForgeHTTPAuthorization):
        server = owner
        client_address = ('127.0.0.1', 55555)
        def _json(self, status, data): self.response = status, data
    def request(method='POST', action='reset', skus=(), native=False, cli=False, origin=None,
                peer='127.0.0.1', host='127.0.0.1:20300'):
        r = Request()
        r.client_address = (peer, 55555)
        r.headers = {'Host': host, 'Content-Type': 'application/json'}
        if native: r.headers['Cookie'] = 'cinter_native=native-cookie'
        if cli: r.headers.update({'X-Cinter-CLI-Token': 'private-cli', 'X-CPH-Token': 'private-api'})
        if origin: r.headers['Origin'] = origin
        body = json.dumps({'action': action, 'skus': skus}).encode()
        r.headers['Content-Length'] = str(len(body))
        r.rfile = io.BytesIO(body)
        r._entitlement_test(method)
        return r.response
    assert request()[0] == 403
    assert request(cli=True, peer='192.0.2.10')[0] == 403
    assert request('GET', native=True, peer='192.0.2.10')[0] == 403
    assert request(cli=True, host='other.invalid:20300')[0] == 403
    assert request(native=True, origin='http://127.0.0.1:20300')[0] == 403
    assert request(cli=True)[0] == 200
    assert request('GET', native=True)[1]['test_mode'] is True
    assert request(action='checkout', skus=['studio'], native=True)[0] == 403
    assert request(action='checkout', skus=['studio'], native=True, origin='https://other.invalid')[0] == 403
    assert request(action='checkout', skus=['designer'], native=True, origin='http://127.0.0.1:20300')[1]['entitlements'] == ['media', 'voxel']
    owner.development_entitlements = DevelopmentEntitlements(False)
    assert request(cli=True)[0] == 403


def test_development_entitlement_navigation():
    import shutil
    node = shutil.which('node')
    if not node: pytest.skip('Node.js not installed')
    script = r'''
    const fs = require('fs'), vm = require('vm'), assert = require('assert');
    const source = fs.readFileSync(process.argv[1], 'utf8');
    global.window = global; global.CINTERFORGE_DESKTOP_HOST = true;
    global.location=new URL('http://localhost:20380');
    global.document = {documentElement:{dataset:{cinterDesktop:'true'}},getElementById:()=>null};
    vm.runInThisContext(source,{filename:process.argv[1]});
    const registry = JSON.parse(fs.readFileSync(process.argv[2],'utf8'));
    const controls = new Set(registry.workspaces.filter(e=>e.featureFlag.includes('Desktop')).map(e=>e.name));
    let timer, events=0;
    global.setInterval=(fn,delay)=>{assert.equal(delay,1000);timer=fn;return 1;};
    global.dispatchEvent=event=>{assert.equal(event.type,'cinterforge-entitlements-changed');events++;};
    Object.assign(Cinter,{app_mode:'Desktop', gDesktopDevelopmentAccess:true, gDesktopFullAccess:true,
      gDesktopEntitlements:new Set(),gCurrentWorkspaceName:'Code',gWorkspaces:registry,gOriginalWorkspacesJSON:registry,
      gWorkspaceSettings:Object.fromEntries(registry.workspaces.map(e=>[e.name,{workspaces:{}}])),
      gComponents:{WorkspaceSwitcher:{RemoveSession:n=>controls.delete(n)}},
      EnsureWorkspaceControl(n){controls.add(n)},WorkspaceButtonClicked(n){this.gCurrentWorkspaceName=n;}});
    // Execute the actual lifecycle transition, with workspace-specific init bodies
    // stubbed. This catches the registry-to-instance-map replacement at startup.
    for(const name of ['CollectionWorkspace','VaultWorkspace','IdentifireWorkspace','CinterHelp','MosaicWorkspace','ForgeWorkspace',
      'BreweryWorkspace','CinterWorkspace','LobbyWorkspace','DesignSystemWorkspace','ResearchWorkspace','ViewARWorkspace','PluginWorkspace','TemplateWorkspace','UniverseWorkspace'])
      global[name]=class {init(c,settings,done){done();}};
    Cinter.InitializeWorkspaces(()=>{});
    assert.equal(Cinter.gWorkspaces.workspaces,undefined);
    assert.equal(typeof timer,'function');
    let snapshot={revision:1,test_mode:true,entitlements:[]};
    global.fetch=async(url,options)=>{assert.equal(url,'/api/dev/entitlements');assert.equal(options.credentials,'same-origin');return {ok:true,json:async()=>snapshot};};
    (async()=>{
      // Deliberately fail one projection: retry the same revision on the next poll.
      const remove=Cinter.gComponents.WorkspaceSwitcher.RemoveSession;
      Cinter.gComponents.WorkspaceSwitcher.RemoveSession=()=>{throw Error('fixture: navigation not ready');};
      await timer();
      assert.notEqual(Cinter._entitlementRevision,1);
      Cinter.gComponents.WorkspaceSwitcher.RemoveSession=remove;
      await timer();
      assert.deepEqual(Cinter.gActiveWorkspaces,['Terminal','Collection','Cinter','Forge','Universe','Publish']);
      assert.equal(Cinter.gCurrentWorkspaceName,'Terminal');
      assert(!controls.has('Identifire') && !controls.has('Vault'));
      assert.equal(Cinter._entitlementRefreshError,false);
      snapshot={revision:2,test_mode:true,entitlements:['code','media','vault']}; await timer();
      assert(controls.has('Code') && controls.has('Media') && controls.has('Vault') && !controls.has('Voxel'));
      Cinter.gCurrentWorkspaceName = 'Media';
      snapshot={revision:3,test_mode:true,entitlements:['code']}; await timer();
      assert.equal(Cinter.gCurrentWorkspaceName,'Terminal');
      snapshot={revision:2,test_mode:true,entitlements:['media']}; await timer();
      assert(!controls.has('Media'));
      snapshot={revision:4,test_mode:false,entitlements:[]}; await timer();
      assert.equal(Cinter.gActiveWorkspaces.length,11);
      assert.equal(controls.size,11);
      assert.equal(events,4);
    })().catch(error=>{console.error(error);process.exitCode=1;});
    '''
    result = subprocess.run([node, '-e', script, str(WEBAPP/'static/Code/CinterForge.js'),
                             str(WEBAPP/'static/Code/Workspaces/Workspaces.json')], capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


def test_development_entitlement_workspace_controls_and_story_menu():
    """Actual workspace button and native-menu models in a browser DOM; fixture transport."""
    import shutil
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable: pytest.skip('Chromium not installed')
    registry = json.loads((WEBAPP/'static/Code/Workspaces/Workspaces.json').read_text())
    catalog = json.loads((REPO/'webapp/data/application_menus.json').read_text())
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=executable, args=['--no-sandbox'], timeout=10000)
        try:
            page = browser.new_page()
            page.set_default_timeout(5000)
            page.set_content('<div data-workspace-switcher data-workspace-switcher-style="label-group"></div><div id="code-menu-zone"></div>')
            page.add_script_tag(path=WEBAPP/'static/Code/CinterForge.js')
            page.evaluate("""({registry,catalog}) => {
                window.CINTERFORGE_DESKTOP_HOST=true;
                Object.assign(window.Cinter,{app_mode:'Desktop',gDesktopDevelopmentAccess:true,gDesktopFullAccess:true,
                    gDesktopEntitlements:new Set(),gOriginalWorkspacesJSON:registry,gWorkspaces:{Collection:{}},
                    gCurrentWorkspaceName:'Code',gComponents:{},
                    WorkspaceButtonClicked(name){this.gCurrentWorkspaceName=name;this.gComponents.WorkspaceSwitcher.SetActiveWorkspace(name);}});
                window.storyRequests=0;window.nativeModels={};
                window.cinterNative=async model=>{nativeModels[model.name]=model.items;};
                window.CinterForgeAPI={create:()=>async ()=>{storyRequests++;if(Cinter.gDesktopEntitlementTest&&!Cinter.gDesktopEntitlements.has('code'))throw Error('Unexpected unauthorized poll');
                    return {current:'STORY-Dracula',folders_ready:true,can_build:true,recent:[]};}};
                window.CinterForgeTerminals={createVTOutput:()=>({})};
                window.fetch=async url=>{if(url!=='http://localhost:20380/data/application_menus.json')throw Error('Unexpected fetch '+url);return {ok:true,json:async()=>catalog};};
            }""", {'registry':registry,'catalog':catalog})
            page.add_script_tag(path=WEBAPP/'static/Code/Components/WorkspaceSwitcher.js')
            page.add_script_tag(path=REPO/'webapp/client/CinterForgeClientState.js')
            # set_content has an opaque origin. Only substitute the fixture
            # transport origin, not the menu or entitlement implementation.
            page.evaluate("Object.assign(CinterForgeClientState,{platform:'mac',CODE_MENU_NAMES:[],titleMenus:[],ownerURL:relative=>new URL(relative,'http://localhost:20380/').href})")
            page.add_script_tag(path=REPO/'webapp/client/CinterForgeMenus.js')
            page.evaluate("""async()=>{
                Cinter.gOriginalWorkspacesJSON.workspaces.forEach((entry,i)=>{
                    if(Cinter.IsWorkspaceAvailable(entry)) Cinter.EnsureWorkspaceControl(entry.name,'workspaceBtn'+i,'');
                });
                Cinter.gComponents.WorkspaceSwitcher.SetVisible(true);
                Cinter.gComponents.WorkspaceSwitcher.EnsureControl('asset-session','assetSession','',{label:'Asset Viewer',close:async()=>{}});
                await CinterForgeClientState.initializeApplicationMenus();
            }""")
            def names():
                return page.locator('[data-workspace-switcher] [data-workspace]').evaluate_all('nodes=>nodes.map(n=>n.dataset.workspace)')
            assert len(names()) == 12
            page.evaluate('Cinter.ApplyDevelopmentEntitlements({revision:1,test_mode:true,entitlements:[]})')
            assert names() == ['Terminal','Collection','Cinter','Forge','Universe','Publish','asset-session']
            assert page.evaluate('Cinter.gCurrentWorkspaceName') == 'Terminal'
            assert page.evaluate('nativeModels.Story.filter(x=>!x.separator).every(x=>x.enabled===false)')
            assert page.evaluate("nativeModels.Terminal.find(x=>x.action==='terminal:code').enabled") is False
            page.evaluate('CinterForgeClientState.refreshStoryMenu()')
            assert page.evaluate('storyRequests') == 1
            page.evaluate('Cinter.ApplyDevelopmentEntitlements({revision:2,test_mode:true,entitlements:["code","media"]})')
            assert names() == ['Terminal','Collection','Cinter','Forge','Universe','Code','Publish','Media','asset-session']
            assert page.evaluate("nativeModels.Story.find(x=>x.action==='command:story build').enabled") is True
            assert page.evaluate('storyRequests') == 2
            page.evaluate('Cinter.ApplyDevelopmentEntitlements({revision:3,test_mode:false,entitlements:[]})')
            assert len(names()) == 12
            assert len(set(names())) == 12
        finally:
            browser.close()


@pytest.mark.parametrize('has_editing_model', [True, False])
def test_forge_first_entry_download_progress_retry_and_inventory(has_editing_model):
    """Real Forge methods and native-select DOM, with simulated HTTP and install inventory."""
    import shutil
    playwright = pytest.importorskip('playwright.sync_api')
    executable = shutil.which('chromium') or shutil.which('chromium-browser')
    if not executable: pytest.skip('Chromium not installed')
    with playwright.sync_playwright() as engine:
        browser = engine.chromium.launch(executable_path=executable, args=['--no-sandbox'])
        try:
            page = browser.new_page()
            page.set_content('<select id="model-select" data-cinterui-source="generative_models"></select>'
                             '<select data-cinterui-source="style_presets"></select>'
                             '<details id="forge-native-model-manager" hidden><div id="forge-native-model-list"></div>'
                             '<p id="forge-native-model-status"></p></details>')
            page.add_script_tag(path=WEBAPP/'static/Code/Workspaces/Forge/Forge.js')
            page.add_script_tag(path=WEBAPP/'static/Code/Components/PanelRenderer.js')
            page.evaluate("""hasEditing => {
                window.CINTERFORGE_HOST_MODE='Terminal';
                window.fixture = {phase:'absent', posts:0, refreshes:0, modelChanges:0};
                const model={id:'mitsua-diffusion-one', name:'Mitsua Diffusion One'};
                const editing={id:'depth',value:'depth',label:'Depth Anything',selection_kind:'imaging_model'};
                const base={id:'base',value:'Base',label:'Base'};
                window.forge=new ForgeWorkspace();
                forge._forgeEnterToken=1; forge._forgeWorkspaceActive=true;
                forge.gCinter={gCurrentControlCard:{metadata:{model_id:hasEditing?'depth':'',model_preset:hasEditing?'depth':''}},cinteruiSources:{}};
                const service={getMenu:async query=>query.type==='forge-loras'?[base]:
                    (fixture.phase==='complete'?[{...model,value:model.id,label:model.name,selection_kind:'sd_model'}]:[]).concat(hasEditing?[editing]:[]),
                    refreshAfterNativeModelInstall:async()=>{fixture.refreshes++;}};
                forge.getForgeInstalledContentService=()=>service;
                forge.applyForgeModelSelection=(card,row)=>{card.metadata.model_id=row.id;card.metadata.model_preset=row.value;return row;};
                forge.normalizeForgeStyleSelection=(card)=>{card.metadata.style_preset='Base';};
                forge.SyncHiddenGenerateFields=()=>{};
                const select=document.getElementById('model-select');
                select.addEventListener('change',()=>fixture.modelChanges++);
                window.fetch=async (url,opts)=>{
                    if(url!=='/card-service/native/forge-models') throw Error('unexpected '+url);
                    if(opts.method==='POST') {
                        if(JSON.parse(opts.body).model_id!==model.id) throw Error('wrong model');
                        fixture.posts++; fixture.phase='running';
                    }
                    const phase=fixture.phase;
                    const job=phase==='absent'?{}:phase==='running'?{state:'running',downloaded_bytes:1048576,total_bytes:4194304,message:'weights'}:phase==='failed'?{state:'failed',message:'network failure'}:{state:'complete'};
                    return {ok:true,json:async()=>({ok:true,models:[{...model,installed:phase==='complete',job}]})};
                };
                return (async()=>{
                    await forge.loadInstalledFeatureMenuData(false);
                    forge.refreshForgeSelectControl('generative_models',forge.gCinter.gCurrentControlCard.metadata.model_id);
                    forge.bindNativeModelManager();
                })();
            }""", has_editing_model)
            page.wait_for_function("fixture.posts===1 && [...document.querySelectorAll('option')].some(o=>o.textContent.includes('25%'))")
            assert page.locator('option[data-native-model-action="__forge_acquire__mitsua-diffusion-one"]').is_disabled()
            assert page.locator('#model-select').input_value() == ('depth' if has_editing_model else '')
            # Leaving and returning while acquisition is running must not start it twice.
            page.evaluate('forge._forgeEnterToken++; forge.bindNativeModelManager()')
            page.wait_for_function("[...document.querySelectorAll('option')].some(o=>o.textContent.includes('25%'))")
            assert page.evaluate('fixture.posts') == 1
            page.evaluate("fixture.phase='failed'")
            page.wait_for_function("[...document.querySelectorAll('option')].some(o=>o.textContent.includes('Download failed'))")
            page.locator('#model-select').select_option('__forge_acquire__mitsua-diffusion-one')
            page.wait_for_function('fixture.posts===2')
            assert page.evaluate('fixture.modelChanges') == 0  # retry is not a model selection
            page.evaluate("fixture.phase='complete'")
            page.wait_for_function("fixture.refreshes===1 && !!document.querySelector('#model-select option[value=mitsua-diffusion-one]')")
            assert page.locator('#model-select option[value=mitsua-diffusion-one]').count() == 1
            assert page.locator('#model-select option[data-native-model-action="__forge_acquire__mitsua-diffusion-one"]').count() == 0
            page.evaluate('forge._forgeEnterToken++; forge.bindNativeModelManager()')
            page.wait_for_timeout(100)
            assert page.evaluate('fixture.posts') == 2
            assert page.evaluate('fixture.refreshes') == 1
        finally:
            browser.close()


def test_forge_model_route_reports_actual_subprocess_progress(tmp_path):
    import sys
    script = r'''
import asyncio, json, os, sys, types
from pathlib import Path
sys.path.insert(0, sys.argv[1])
uci=types.ModuleType('cf.io.CinterUCI'); uci.writeEXIF=lambda *a:None
files=types.ModuleType('cf.io.CinterFileIO'); files.__getattr__=lambda name: (lambda *a:None) if not name.startswith('__') else None
sys.modules[uci.__name__]=uci;sys.modules[files.__name__]=files
from cf.io import CinterHTTP as http, CinterPluginCatalog as catalog
from aiohttp import web
from aiohttp.test_utils import TestClient, TestServer
root=Path(sys.argv[2]); root.mkdir(exist_ok=True)
app_root=root/'Application'; worker=app_root/'PluginsModelAcquisition/pipeline/build/models/model_pipeline.py'
worker.parent.mkdir(parents=True)
worker.write_text("import time, pathlib, sys\nroot=pathlib.Path(sys.argv[-1])\n(root/'starts').write_text('one')\nprint('[ForgeModelProgress] {\"downloaded_bytes\":3,\"total_bytes\":9,\"member\":\"fixture\"}',flush=True)\nwhile not (root/'finish').exists(): time.sleep(.02)\n(root/'installed').touch()\n")
http.__file__=str(app_root/'cf/io/CinterHTTP.py')
http._forge_model_native_root=lambda:root
catalog.desktop_forge_model_status=lambda _: [dict(id='mitsua-diffusion-one',name='Mitsua',installed=(root/'installed').exists())]
os.environ['CINTERFORGE_DESKTOP_APP_ROOT']=str(app_root);os.environ['CINTERFORGE_DESKTOP_USER_DATA_ROOT']=str(root)
async def main():
    app=web.Application();app.router.add_route('*','/native/forge-models',http.handle_forge_models)
    async with TestClient(TestServer(app)) as client:
        path='/native/forge-models'; payload={'model_id':'mitsua-diffusion-one'}
        async def get():
            async with client.get(path) as response:
                assert response.status==200; return (await response.json())['models'][0]
        assert (await get())['job']=={}
        for _ in range(2):
            async with client.post(path,json=payload) as response: assert response.status==200
        for _ in range(100):
            row=await get()
            if row['job'].get('downloaded_bytes')==3: break
            await asyncio.sleep(.02)
        assert row['job']['total_bytes']==9 and row['job']['state']=='running',row
        (root/'finish').touch()
        await http._forge_model_jobs[payload['model_id']]['_task']
        row=await get();assert row['installed'] and row['job']['state']=='complete',row
        async with client.post(path,json=payload) as response: assert response.status==200
        assert (await get())['job']['state']=='complete'
asyncio.run(main())
'''
    result = subprocess.run([sys.executable, '-c', script, str(REPO.parent/'CinterForgeServer'), str(tmp_path)],
                            capture_output=True, text=True, timeout=15)
    assert result.returncode == 0, result.stdout + result.stderr


# Offline macOS distribution: only Card data is external; native package tools
# are exercised as explicit boundary doubles on non-Mac test hosts.
@pytest.fixture
def offline_catalog_fixture(tmp_path):
    from webapp.runtime import CinterForgeOfflineCatalog as contract
    source = tmp_path / 'Catalog'
    (source / 'Packs').mkdir(parents=True)
    (source / 'Templates').mkdir()
    (source / contract.CATALOG_METADATA).write_text('{"catalog":"fixture"}')
    (source / 'Packs/PACK-CINTER-Example.jpg').write_bytes(b'\xff\xd8\xffpack')
    (source / 'Templates/CONV-CINTER.jpg').write_bytes(b'\xff\xd8\xffmodel')
    return source, contract.inventory(source)


def test_mac_offline_catalog_resolver(tmp_path, offline_catalog_fixture):
    from webapp.runtime import CinterForgeOfflineCatalog as contract
    import shutil
    source, raw = offline_catalog_fixture
    service, user, shared = (tmp_path / n for n in ('Service', 'User', 'Shared'))
    service.mkdir()
    assert contract.resolve(service, user, shared_root=shared) == service / 'Catalog'
    (service / contract.MANIFEST).write_bytes(raw)
    with pytest.raises(RuntimeError, match='Required offline Catalog missing'):
        contract.resolve(service, user, shared_root=shared)
    local = contract.install_local(source, raw, user)
    assert contract.resolve(service, user, shared_root=shared) == local
    assert contract.install_local(source, raw, user) == local
    actual = shared / contract.identity(raw)
    shutil.copytree(source, actual)
    assert contract.resolve(service, user, shared_root=shared) == actual
    # A bad primary source must not silently fall back to a local older copy.
    (actual / 'Templates/CONV-CINTER.jpg').write_bytes(b'\xff\xd8\xffwrong')
    with pytest.raises(RuntimeError, match='checksum mismatch'):
        contract.resolve(service, user, shared_root=shared)
    (service / 'Catalog').mkdir()
    with pytest.raises(RuntimeError, match='ambiguous'):
        contract.resolve(service, user, shared_root=shared)


@pytest.mark.parametrize('problem', ['missing', 'extra', 'tampered', 'symlink', 'code', 'bad-jpeg'])
def test_mac_offline_catalog_rejects_unsafe_data(offline_catalog_fixture, problem):
    from webapp.runtime import CinterForgeOfflineCatalog as contract
    root, raw = offline_catalog_fixture
    item = root / 'Templates/CONV-CINTER.jpg'
    if problem == 'missing':
        item.unlink()
    elif problem == 'extra':
        (root / 'Packs/Extra.jpg').write_bytes(b'\xff\xd8\xffextra')
    elif problem == 'tampered':
        item.write_bytes(b'\xff\xd8\xffwrong')
    elif problem == 'symlink':
        item.unlink()
        item.symlink_to(root / 'Packs/PACK-CINTER-Example.jpg')
    elif problem == 'code':
        (root / 'Packs/execute.dylib').write_bytes(b'\xcf\xfa\xed\xfe')
    else:
        item.write_bytes(b'not a card')
    with pytest.raises(RuntimeError):
        contract.verify(root, raw)


def test_mac_offline_catalog_preinstall_checks_real_files(tmp_path, offline_catalog_fixture):
    # Exercise the actual authored shell script, substituting only the system
    # destination and macOS stat syntax for this isolated POSIX test.
    from host.mac import mac_dmg
    from webapp.runtime import CinterForgeOfflineCatalog as contract
    import sys
    import shutil
    if sys.platform != 'linux' or os.getuid() != 0:
        pytest.skip('root-owned isolated Linux fixture for macOS installer script')
    source, raw = offline_catalog_fixture
    root = tmp_path / 'SystemLibrary'
    root.mkdir()
    scripts = tmp_path / 'Scripts'
    scripts.mkdir()
    script = mac_dmg.OFFLINE_SCRIPT.read_text().replace('/Library', str(root))
    script = script.replace("/usr/bin/stat -f '%u'", "/usr/bin/stat -c '%u'")
    script = script.replace("/usr/bin/stat -f '%Lp'", "/usr/bin/stat -c '%a'")
    preinstall = scripts / 'preinstall'
    preinstall.write_text(script)
    (scripts / 'catalog-id').write_text(contract.identity(raw) + '\n')
    (scripts / 'catalog-files').write_text(mac_dmg._catalog_checksum_list(contract.records(raw)))
    pkg = source.parent / mac_dmg.OFFLINE_INSTALLER
    pkg.touch()
    destination = root / 'Application Support/CinterForge/OfflineCatalogs' / contract.identity(raw)
    env = dict(os.environ)
    env.pop('PACKAGE_PATH', None)
    command = ['/bin/sh', str(preinstall), str(pkg), '/', '/']
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    contract.verify(destination, raw)
    old = (destination / 'Templates/CONV-CINTER.jpg').read_bytes()
    (source / 'Templates/CONV-CINTER.jpg').write_bytes(b'\xff\xd8\xffwrong')
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and 'checksum mismatch' in result.stderr
    assert (destination / 'Templates/CONV-CINTER.jpg').read_bytes() == old
    assert not list(destination.parent.glob('Install-*'))
    shutil.rmtree(source)
    result = subprocess.run(command, env=env, capture_output=True, text=True)
    assert result.returncode != 0 and 'Catalog missing' in result.stderr
    contract.verify(destination, raw)


@pytest.mark.parametrize('cleanup', ['normal', 'root-race', 'nested-race', 'persistent', 'permission'])
def test_mac_offline_dmg_only_notarizes_installer(tmp_path, monkeypatch, offline_catalog_fixture, capsys, cleanup):
    from host.mac import mac_app, mac_dmg, xcode_signing
    from webapp.runtime import CinterForgeOfflineCatalog as contract, CinterForgePaths
    import errno
    from contextlib import contextmanager
    import plistlib
    import shutil
    source, raw = offline_catalog_fixture
    builds = tmp_path / 'Builds'
    builds.mkdir()
    app = builds / 'CinterForge Terminal.app'
    service = app / contract.APP_RELATIVE
    shutil.copytree(source, service / 'Catalog')
    (app / 'Contents/MacOS').mkdir(parents=True)
    (app / 'Contents/MacOS/CinterForgeTerminal').write_bytes(b'fixture-native-code')
    (app / 'Contents/Info.plist').write_bytes(plistlib.dumps({'CFBundleVersion': '2026.11.23'}))
    runtime = app / 'Contents/Resources/Builds/Python/Host/mac/arm64/2026.11.23/webapp/runtime'
    runtime.mkdir(parents=True)
    (runtime / 'CinterForgeOfflineCatalog.py').write_text('# actual packaged runtime marker fixture')
    output = builds / 'CinterForgeTerminal-mac.dmg'
    calls, submits, validated = [], [], []
    volume, archived = {}, {}
    monkeypatch.setattr(mac_dmg, '_require_mac', lambda: None)
    monkeypatch.setattr(mac_dmg, '_validate_app', lambda app: (app / 'Contents/MacOS/CinterForgeTerminal').read_bytes())
    monkeypatch.setattr(mac_dmg, '_application_team', lambda app: 'TEAM123456')
    monkeypatch.setattr(xcode_signing, 'installer_signing_identity', lambda team: 'Developer ID Installer: Fixture')
    monkeypatch.setattr(mac_dmg, '_seal_offline_app', lambda app, public: calls.append('outer seal'))
    monkeypatch.setattr(mac_dmg, '_verify_installer', lambda pkg, team: validated.append(pkg.name))
    monkeypatch.setattr(mac_dmg, '_notarize_container', lambda pkg, profile: submits.append((pkg.name, profile)))
    # Native execution is a fixture boundary here, not Mac application acceptance.
    # Run the real Catalog installation and verify that the exact extracted
    # executable and isolated user data reach the existing native UI test owner.
    accepted = []
    user_data = builds / 'Intermediates/FixtureUserData'
    user_data.mkdir(parents=True)
    monkeypatch.setattr(CinterForgePaths, 'application_root', lambda **_: user_data)
    monkeypatch.setattr(mac_app, 'require_native_ui_port_free', lambda: None)

    def accept(builds_arg, *, launcher, install_root):
        assert builds_arg == builds
        assert launcher.read_bytes() == b'fixture-native-code'
        assert install_root.is_relative_to(user_data)
        accepted.append(install_root)

    monkeypatch.setattr(mac_app, 'accept_native_ui', accept)
    real_rmdir = os.rmdir
    attempts = []

    def rmdir(path, *args, **kwargs):
        name = Path(path).name
        # Inject only after the verified artifact has been promoted, never
        # during the earlier package inspections or native acceptance.
        target = name == 'Content' if cleanup == 'nested-race' else name.startswith('OfflinePublish-')
        if output.is_file() and target and cleanup != 'normal' and (not attempts or cleanup in ('persistent', 'permission')):
            attempts.append(path)
            code = errno.EACCES if cleanup == 'permission' else errno.ENOTEMPTY
            raise OSError(code, os.strerror(code), str(path))
        return real_rmdir(path, *args, **kwargs)

    monkeypatch.setattr(os, 'rmdir', rmdir)

    def run(command, **kwargs):
        if command[0] == '/usr/bin/pkgbuild':
            assert '--timestamp' in command
            payload = Path(command[command.index('--root') + 1])
            scripts = Path(command[command.index('--scripts') + 1])
            copied_app = payload / 'Applications' / app.name
            assert not (copied_app / contract.APP_RELATIVE / 'Catalog').exists()
            assert (copied_app / contract.APP_RELATIVE / contract.MANIFEST).read_bytes() == raw
            assert (copied_app / 'Contents/MacOS/CinterForgeTerminal').read_bytes() == b'fixture-native-code'
            archived['payload'], archived['scripts'] = payload, scripts
            Path(command[-1]).write_bytes(b'installer-pkg')
            return subprocess.CompletedProcess(command, 0)
        pytest.fail(f'Unexpected subprocess: {command}')

    def native(command):
        if command[0] == '/usr/bin/ditto':
            shutil.copytree(command[1], command[2])
        elif command[:2] == ['/usr/sbin/pkgutil', '--expand-full']:
            root = Path(command[-1]); root.mkdir()
            shutil.copytree(archived['payload'], root / 'Payload')
            shutil.copytree(archived['scripts'], root / 'Scripts')
        elif command[:2] == ['/usr/bin/hdiutil', 'create']:
            volume['path'] = Path(command[command.index('-srcfolder') + 1])
            Path(command[-1]).write_bytes(b'final-dmg')
        elif command[:2] == ['/usr/bin/hdiutil', 'verify']:
            pass
        else:
            pytest.fail(f'Unexpected native command: {command}')

    @contextmanager
    def mount(dmg, builds):
        yield volume['path']

    monkeypatch.setattr(mac_dmg.subprocess, 'run', run)
    monkeypatch.setattr(mac_dmg, '_run', native)
    monkeypatch.setattr(mac_dmg, 'mounted_dmg', mount)
    scratch = builds / 'Intermediates/CinterForgeTerminal/DMG'
    if cleanup in ('persistent', 'permission'):
        with pytest.raises(OSError) as error:
            mac_dmg.create_offline_dmg(app, output, builds, public=True, notary_profile='fixture')
        assert error.value.errno == (errno.ENOTEMPTY if cleanup == 'persistent' else errno.EACCES)
        assert len(attempts) == (4 if cleanup == 'persistent' else 1)
        assert len(list(scratch.glob('OfflinePublish-*'))) == 1
    else:
        receipt = mac_dmg.create_offline_dmg(app, output, builds, public=True, notary_profile='fixture')
        assert receipt['notarized'] and not receipt['dmg_notarized']
        assert receipt['notary_upload_bytes'] == len(b'installer-pkg')
        assert receipt['catalog_bytes_excluded'] == sum(r['bytes'] for r in contract.records(raw).values())
        assert receipt['sha256'] == hashlib.sha256(b'final-dmg').hexdigest()
        assert not list(scratch.iterdir())
        assert len(attempts) == (0 if cleanup == 'normal' else 1)
        if cleanup != 'normal':
            assert 'Reconciled transient cleanup' in capsys.readouterr().out
    assert calls == ['outer seal']
    assert submits == [(mac_dmg.OFFLINE_INSTALLER, 'fixture')]
    assert validated == [mac_dmg.OFFLINE_INSTALLER, mac_dmg.OFFLINE_INSTALLER]
    assert len(accepted) == 1 and not accepted[0].exists()
    assert output.read_bytes() == b'final-dmg'
    contract.verify(service / 'Catalog', raw)  # original signed Build not touched


def test_mac_offline_installer_requires_matching_keychain_identity(monkeypatch):
    from host.mac import xcode_signing
    team = 'TEAM123456'
    app = 'A' * 40
    installer = 'B' * 40
    other = 'C' * 40
    output = '\n'.join((f'1) {app} "Developer ID Application: Example ({team})"',
                        f'2) {installer} "Developer ID Installer: Example ({team})"',
                        f'3) {other} "Developer ID Installer: Other (OTHER12345)"'))
    monkeypatch.delenv('CINTER_MAC_INSTALLER_IDENTITY', raising=False)
    monkeypatch.setattr(xcode_signing.subprocess, 'run', lambda *a, **k: subprocess.CompletedProcess(a[0], 0, output, ''))
    assert xcode_signing.installer_signing_identity(team) == f'Developer ID Installer: Example ({team})'
    monkeypatch.setenv('CINTER_MAC_INSTALLER_IDENTITY', other)
    with pytest.raises(RuntimeError, match='Developer ID Installer'):
        xcode_signing.installer_signing_identity(team)


@pytest.mark.parametrize('mode', ['success', 'cancel', 'timeout', 'other_error', 'missing_package', 'bad_signature'])
def test_mac_installer_signing_access_preflight(tmp_path, monkeypatch, mode):
    from host.mac import xcode_signing as signing
    identity = 'Developer ID Installer: Fixture (TEAM123456)'
    monkeypatch.setattr(signing, 'installer_signing_identity', lambda: identity)
    calls = []

    def run(command, **kwargs):
        calls.append(command)
        if command[0] == '/usr/bin/pkgbuild':
            assert command[command.index('--sign') + 1] == identity
            assert '--timestamp' in command and kwargs['timeout'] == 180
            assert (Path(command[command.index('--root') + 1]) / 'probe.txt').is_file()
            if mode == 'timeout':
                raise subprocess.TimeoutExpired(command, 180)
            if mode == 'cancel':
                return subprocess.CompletedProcess(command, 1, '', 'CSSMERR_CSP_USER_CANCELED')
            if mode == 'other_error':
                return subprocess.CompletedProcess(command, 1, '', 'timestamp service unavailable')
            if mode != 'missing_package':
                Path(command[-1]).write_bytes(b'fixture signed package')
            return subprocess.CompletedProcess(command, 0, '', '')
        assert command[:2] == ['/usr/sbin/pkgutil', '--check-signature']
        return subprocess.CompletedProcess(command, 0, '    1. ' + (identity if mode != 'bad_signature' else 'Other'), '')

    monkeypatch.setattr(signing.subprocess, 'run', run)
    if mode == 'success':
        assert signing.require_installer_signing_access(tmp_path) == identity
    else:
        expected = {'cancel': 'Keychain did not authorize', 'timeout': 'timed out',
                    'other_error': 'timestamp service unavailable', 'missing_package': 'did not produce',
                    'bad_signature': 'signature could not be verified'}
        with pytest.raises(RuntimeError, match=expected[mode]):
            signing.require_installer_signing_access(tmp_path)
    assert len(calls) == (2 if mode in ('success', 'bad_signature') else 1)
    assert not list((tmp_path / 'Intermediates/CinterForgeTerminal/DMG').iterdir())


@pytest.mark.parametrize('target', ['mac', 'all'])
@pytest.mark.parametrize('configured', [True, False])
def test_mac_build_resolves_signing_before_runtime_work(monkeypatch, target, configured):
    import runpy
    from host.mac import xcode_signing
    driver = runpy.run_path(str(REPO / 'Cinter'))
    monkeypatch.setattr(driver['platform'], 'system', lambda: 'Darwin')
    identity, profile = 'A' * 40, 'FixtureNotary'
    monkeypatch.delenv('CINTER_MAC_SIGN_IDENTITY', raising=False)
    monkeypatch.delenv('CINTER_MAC_NOTARY_PROFILE', raising=False)
    monkeypatch.setattr(xcode_signing, 'release_signing_environment', lambda: {
        'CINTER_MAC_SIGN_IDENTITY': identity, 'CINTER_MAC_NOTARY_PROFILE': profile,
    } if configured else {})

    class ReachedRuntimeBoundary(Exception):
        pass

    def runtime(phase, targets):
        assert phase == 'build'
        assert targets == (('mac',) if target == 'mac' else ('mac', 'linux', 'win'))
        assert os.environ.get('CINTER_MAC_SIGN_IDENTITY') == (identity if configured else None)
        assert os.environ.get('CINTER_MAC_NOTARY_PROFILE') == (profile if configured else None)
        raise ReachedRuntimeBoundary

    monkeypatch.setitem(driver['main'].__globals__, '_runtime_environment_for_apps', runtime)
    with pytest.raises(ReachedRuntimeBoundary):
        driver['main'](['build', target])


def test_mac_combined_publish_propagates_signing_to_child_phases(monkeypatch):
    import runpy
    from host.mac import mac_app, xcode_signing
    driver = runpy.run_path(str(REPO / 'Cinter'))
    monkeypatch.setattr(driver['platform'], 'system', lambda: 'Darwin')
    monkeypatch.setattr(mac_app, 'require_native_ui_port_free', lambda: None)
    monkeypatch.delenv('CINTER_MAC_SIGN_IDENTITY', raising=False)
    monkeypatch.delenv('CINTER_MAC_NOTARY_PROFILE', raising=False)
    identity, profile = 'A' * 40, 'FixtureNotary'
    monkeypatch.setattr(xcode_signing, 'release_signing_environment', lambda: {
        'CINTER_MAC_SIGN_IDENTITY': identity, 'CINTER_MAC_NOTARY_PROFILE': profile,
    })
    monkeypatch.setattr(xcode_signing, 'require_installer_signing_access', lambda *_: None)
    calls = []

    def invoke(*args, **kwargs):
        if 'cf.hosted.federation_publish' in args:
            assert not calls
            calls.append('relay')
            return
        assert os.environ['CINTER_MAC_SIGN_IDENTITY'] == identity
        assert os.environ['CINTER_MAC_NOTARY_PROFILE'] == profile
        calls.append(args[3])

    monkeypatch.setitem(driver['main'].__globals__, 'invoke', invoke)
    assert driver['main'](['all', 'mac', 'publish', 'beta']) == 0
    assert calls == ['relay', 'setup', 'build', 'stage', 'test', 'publish']


@pytest.mark.parametrize('args', [['all', 'all', 'publish', 'beta'],
                                 ['all', 'mac', 'publish', 'beta'],
                                 ['publish', 'cfterminal', 'all', 'beta'],
                                 ['publish', 'cfterminal', 'mac', 'release']])
def test_mac_installer_signing_preflight_blocks_expensive_lifecycle(monkeypatch, args):
    import runpy
    from host.mac import mac_app, xcode_signing
    driver = runpy.run_path(str(REPO / 'Cinter'))
    monkeypatch.setattr(driver['platform'], 'system', lambda: 'Darwin')
    monkeypatch.setattr(mac_app, 'require_native_ui_port_free', lambda: None)
    monkeypatch.delenv('CINTER_MAC_SIGN_IDENTITY', raising=False)
    monkeypatch.delenv('CINTER_MAC_NOTARY_PROFILE', raising=False)
    monkeypatch.setattr(xcode_signing, 'release_signing_environment', lambda: {'CINTER_MAC_SIGN_IDENTITY': 'fixture'})
    monkeypatch.setattr(xcode_signing, 'ensure_public_notary_profile', lambda *_: pytest.fail('Notary work started'))
    def blocked(builds):
        raise RuntimeError('Installer private key access denied')
    monkeypatch.setattr(xcode_signing, 'require_installer_signing_access', blocked)
    def invoke(*args, **kwargs):
        if 'cf.hosted.federation_publish' not in args:
            pytest.fail('Lifecycle started')
    monkeypatch.setitem(driver['main'].__globals__, 'invoke', invoke)
    with pytest.raises(RuntimeError, match='Installer private key access denied'):
        driver['main'](args)

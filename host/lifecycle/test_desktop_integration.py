"""Offline integration contract tests; no native UI or production site fixtures.

The actual Terminal session document and WebApp owner registry are inputs. The
small test site and transport doubles deliberately do not claim native acceptance.
"""
import hashlib
import importlib.util
import io
import json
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
        'Terminal', 'Collection', 'Cinter', 'Forge', 'Universe']
    assert {item['name'] for item in desktop if item.get('entitlement')} == {
        'Code', 'Voxel', 'Converter', 'Publisher'}
    assert desktop[0]['nativeWorkspace'] is True
    assert 'Identifire' not in [item['name'] for item in desktop]


@pytest.mark.parametrize('platform', ['mac', 'win', 'linux'])
def test_one_desktop_document(tmp_path, platform):
    # The actual Hugo template determines the shell's mounts. The fixture is
    # only its document boundary; no application code or runtime is replaced.
    template = (WEBAPP / 'layouts/_default/index.html').read_text()
    for marker in ('data-workspace-switcher', 'data-workspace-container', 'id="mainBody"'):
        assert marker in template
    (tmp_path / 'index.html').write_text('<html><head><script src="/Code/CinterForge.js"></script></head>'
        '<body id="mainBody"><div data-workspace-switcher></div><div id="workspace" '
        'data-workspace-container></div></body></html>')
    document = DESKTOP.compose_desktop(tmp_path, REPO / 'webapp', 'test&token', platform).decode()
    assert document.count('<html') == 1 and document.count('<body') == 1
    assert document.count('data-workspace-switcher') == 1
    assert document.count('id="terminal-output"') == 1
    assert document.index('CinterForgeDesktopBootstrap.js') < document.index('/Code/CinterForge.js')
    assert document.index('CinterForgeDesktop.js') < document.index('CinterForgeSessions.js')
    assert document.index('id="workspace"') < document.index('id="cinter-native-workspaces"')
    assert 'data-cph-token="test&amp;token"' in document
    assert f'data-cinter-platform="{platform}"' in document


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
        self.server = SimpleNamespace(server_port=20300, card_service=SimpleNamespace(request=self.request),
                                      log_event=lambda message: None)

    def _native_if_display(self):
        return self.native

    def request(self, method, target, **kwargs):
        self.calls.append((method, target))
        return 200, 'application/json', b'{"test":true}'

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
    ('/cinter/file?ref=DLC/PlugIns/../../private', {}),
    ('/card-service/user?/Cards/../private', {}),
    ('/card-service/automation/installed-plugins?force=true', {}),
    ('/card-service/unknown', {}),
])
def test_proxy_rejects_before_dispatch(path, kwargs):
    handler = Handler(path, **kwargs)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.response[0] in (400, 403)
    assert not handler.calls


@pytest.mark.parametrize('path,target', [
    ('/card-service/Code/Workspaces/app_mode.json?mode=Desktop', '/Code/Workspaces/app_mode.json?mode=Desktop'),
    ('/card-service/gallery?folder=Cards', '/gallery?folder=Cards'),
    ('/card-service/user?/Cards/Example/Example.jpg', '/user?/Cards/Example/Example.jpg'),
    ('/cinter/file?ref=DLC/PlugIns/Templates/Example.jpg', '/cinter/file?ref=DLC/PlugIns/Templates/Example.jpg'),
])
def test_proxy_dispatches_real_route_contract(path, target):
    handler = Handler(path)
    assert DESKTOP.proxy_card_service(handler, 'GET')
    assert handler.calls == [('GET', target)]
    assert handler.response[0] == 200


@pytest.mark.parametrize('target,arch', [('mac', 'arm64'), ('win', 'x64'), ('linux', 'x64')])
def test_missing_owner_artifact_fails_explicitly(tmp_path, target, arch):
    with pytest.raises(FileNotFoundError, match=f'{target}/{arch}/CinterEnv.zip'):
        STAGE.stage_card_service(tmp_path, target, arch, tmp_path / 'CardService')
    assert not (tmp_path / 'CardService').exists()


def test_stage_rejects_invalid_environment(tmp_path):
    archive = tmp_path / 'CinterForgeServer/Staged/0.1.0/Environments/linux/x64/CinterEnv.zip'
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
        root = (builds / 'CinterForgeTerminal/Applications/mac/arm64/Release'
                / 'CinterForge Terminal.app/Contents/Resources/Builds')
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
    from runtime.CinterForgeDesktop import SITE

    if layout == 'installed-steam':
        outer = tmp_path / 'steamapps/common/CinterForge'
        builds = outer / 'Applications/CinterForge Terminal.app/Contents/Resources/Builds'
        storage = outer / 'Applications/TerminalState'
        product = outer / 'CinterForge'
    elif layout == 'installed-standalone':
        builds = tmp_path / 'CinterForge Terminal.app/Contents/Resources/Builds'
        storage = tmp_path / 'State'
        product = storage
    else:
        builds = tmp_path / 'Builds'
        storage = builds
        product = storage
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
    (builds / SITE).mkdir(parents=True)
    (builds / SITE / 'index.html').write_text('<html></html>')
    observed = []

    def check_launch(self, command, *, cwd, env, log=None):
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
from aiohttp import ClientSession, web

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
    output.write_bytes(face)
    (output.parent / 'CONV-RETIRED.jpg').write_bytes(face)
    report = builds / 'Templates/Manifest/template_generation_report.json'
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps({'templates': [{'template': 'CONV-CINTER',
        'output': str(output), 'status': 'generated'}]}))
    pack = builds / 'Intermediates/Packs/PackMasters/PACK-CINTER-Example.jpg'
    pack.parent.mkdir(parents=True)
    pack.write_bytes(face)
    manifest = builds / 'Manifest/pack_dlc_manifest.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'schema': 'cinterforge.pack_dlc_manifest.v1',
        'packs': [{'content_id': 'PACK-CINTER-Example'}]}))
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
                 'CinterFileIO.py', 'CinterSession.py', 'CinterSteam.py'):
        shutil.copy2(server / name, io_root / name)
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
uci.get_cached_embedded_json_blobs = lambda path: {
    "template_json": {"template_name": Path(path).stem}}
sys.modules[uci.__name__] = uci
from cf.io import CinterFileIO as files, CinterHTTP as http
from cf.io.CinterLocalHTTP import start_local_listener
from aiohttp import ClientSession

def forbidden(*args, **kwargs):
    raise AssertionError("Native initialization must not use Steam, source discovery, or allocate a publisher")
files.get_current_steam_id = forbidden
files._cinterforgeSourceCheckoutRootPath = forbidden
files.peek_next_control_card_uci = forbidden
files.save_cinter = forbidden

async def dispatch(cinter):
    await files.initializeServer(cinter)

http.gCinter = types.SimpleNamespace(HandleCinterCommand=dispatch, steam_id_hashed="OLD123")
token = secrets.token_urlsafe(36)

async def verify():
    handle = await start_local_listener(http._make_app(token), "127.0.0.1", 0)
    try:
        async with ClientSession() as client:
            url = f"http://127.0.0.1:{handle.port}/Code/Workspaces/app_mode.json?mode=Desktop"
            async with client.get(url) as response:
                assert response.status == 401
            async with client.get(url, headers={"X-CPH-Token": token}) as response:
                result = await response.json()
                assert response.status == 200, result
                assert result["app_mode"] == "Desktop" and result["default_workspace"] == "Terminal"
                assert result["entitlements"] == [] and result["account_authenticated"] is False
                assert result["steam_id_hashed"] == "" and result["next_control_card_uci"] == ""
                assert [entry["name"] for entry in result["templates"]] == ["CONV-CINTER"]
            storage = Path(os.environ["CINTERFORGE_INSTALL_STORAGE_ROOT"])
            assert (storage / "DLC/PlugIns/Templates/CONV-CINTER.jpg").is_file()
            assert (storage / "DLC/PlugIns/Packs/PACK-CINTER-Example.jpg").is_file()
            assert not (storage / "ServerSettings.json").exists()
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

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
        'Terminal', 'Collection', 'Cinter', 'Forge', 'Universe']
    assert {item['name'] for item in desktop if item.get('entitlement')} == {
        'Code', 'Publish', 'Convert', 'Voxel'}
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
    ('/cinter/file?ref=PlugIns/../../private', {}),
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
    ('/cinter/file?ref=PlugIns/Templates/Example.jpg', '/cinter/file?ref=PlugIns/Templates/Example.jpg'),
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
        root = (builds / 'Applications/CinterForgeTerminal/Applications/mac/arm64/Release'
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
    output.write_bytes(face + b'payload')
    installer = builds / 'Templates/Installers/CONV-CINTER.jpg'
    installer.parent.mkdir(parents=True)
    installer.write_bytes(face)
    (output.parent / 'CONV-RETIRED.jpg').write_bytes(face)
    report = builds / 'Templates/Manifest/template_generation_report.json'
    report.parent.mkdir(parents=True)
    report.write_text(json.dumps({'templates': [{'template': 'CONV-CINTER',
        'output': str(output), 'status': 'generated'}]}))
    pack = builds / 'Intermediates/Packs/PackMasters/PACK-CINTER-Example.jpg'
    pack.parent.mkdir(parents=True)
    pack.write_bytes(face)
    manifest = builds / 'Packs/Manifest/pack_dlc_manifest.json'
    manifest.parent.mkdir(parents=True)
    manifest.write_text(json.dumps({'schema': 'cinterforge.pack_dlc_manifest.v1',
        'packs': [{'content_id': 'PACK-CINTER-Example'}]}))
    import hashlib
    records = []
    for relative, source in [('Packs/' + pack.name, pack), ('Catalog/Packs/' + pack.name, pack),
                             ('Templates/' + output.name, output), ('Catalog/Templates/' + installer.name, installer)]:
        data = source.read_bytes()
        digest = hashlib.sha256(data).hexdigest()
        records.append({'path': relative, 'bytes': len(data), 'sha256': digest,
                        'key': f'CinterForgePlugins/Distribution/beta/Native/Objects/{digest}/{relative}'})
    (manifest.parent / 'plugins_distribution.json').write_text(json.dumps({
        'schema': 'cinterforge.plugins.distribution.v2', 'channel': 'beta', 'family': 'Native', 'files': records}))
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
                 'CinterFileIO.py', 'CinterSession.py', 'CinterSteam.py', 'CinterPluginCatalog.py'):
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
            assert (storage / "PlugIns/Templates/CONV-CINTER.jpg").is_file()
            assert not (storage / "PlugIns/Packs/PACK-CINTER-Example.jpg").exists()
            assert (storage / "Catalog/Packs/PACK-CINTER-Example.jpg").is_file()
            assert (storage / "PlugIns/Templates/CONV-CINTER.jpg").read_bytes().endswith(b"payload")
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
        return driver['main']([action, kind, 'internal', *options])

    content_files = ('RAG/corpus/records.jsonl',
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
    excluded_files = ('Intermediates/RAG/generated.json', 'RegistryBackup/file.json',
                      'RAGBackup/file.json', 'Logs/Registry/update.log')
    local_logs = ('Registry/Logs/update.log', 'Registry/UCReg/registry_cron.log',
                  'RAG/minecraft/datagen_attempt_1.log', 'RAG/minecraft/logs/latest.log')
    if kind == 'content':
        for top in library.CONTENT_FOLDERS:
            (author_builds/top).mkdir(parents=True)
        assert library.CONTENT_FOLDERS == ('Templates', 'SharedCode', 'Lagomorph', 'Research',
                                          'RAG')
        for rel in (*content_files, *registry_files, *excluded_files, *local_logs):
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
def test_installed_if_context_selects_standalone_compiler(tmp_path, monkeypatch, system, arch, folder):
    monkeypatch.syspath_prepend(str(REPO/'webapp'))
    from runtime import CinterForgeDevTools as devtools
    root = tmp_path/'RuntimeEnv'
    bundle = root/'python/iftoolchain'
    tools = bundle/'Tools'
    suffix = '.exe' if system == 'win' else ''
    home = tools/'Inform7'
    def put(path, content='fixture'):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content); path.chmod(0o755)
        return path
    put(bundle/'CinterForgeServer/cf/ifserver/maintenance/story_build.py')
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
        devtools.runtime_if_context(root, tmp_path/'Storage')
    compiler_receipt('6.44')
    _, _, env = devtools.runtime_if_context(root, tmp_path/'Storage')
    assert env['CINTERFORGE_INFORM6'] == str(standalone)
    assert env['CINTERFORGE_INFORM_HOME'] == str(home)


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
    for relative in ('host/lifecycle/test.py', 'webapp/lifecycle/test.py'):
        source = (REPO / relative).read_text()
        assert "server_acceptance_root(builds) / 'Java'" in source
        assert "builds/'Acceptance/" not in source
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
    second = 'Templates/second.svg'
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

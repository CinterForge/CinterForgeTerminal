#!/usr/bin/env python3
# CINTERFORGE SOURCE HEADER — host/lifecycle/test.py
# PURPOSE: Owns the test stage of the existing CinterForgeTerminal lifecycle; generated files remain in sibling Builds.
# OWNERSHIP: This source belongs only to lifecycle; guest acceptance uses lifecycle-owned VM and PTYs.
# STARTUP: Called or loaded by the existing lifecycle/entry point; no
#          hidden dependency provisioning or alternate VM is allowed.
# SHUTDOWN: Release only resources explicitly owned by this component.
# CALLERS: Preserve existing APIs, filenames, CLI flags and data formats.
# KEY CLASSES / METHODS:
#   _run: Run run for this module.
#   _sha256: Handle sha256 through this component's established interfaces.
#   test_linuxkit: Handle test linuxkit through this component's established interfaces.
#   _test_disposable_testgrounds: Exercise the normal installed TestGrounds preparation.
#   run_managed_guest_acceptance: Run run managed guest acceptance for this module.
#   _run_with_guest_test_environment: Run run with guest test environment for this module.
#   RepositoryContractSmoke: class responsible for repositorycontractsmoke
#   RepositoryContractSmoke.test_01_single_root_smoke_file: All repository smoke tests are physically here, not merely excluded.
#   ...and 14 additional internal entry points; see their local documentation.
# MAINTENANCE: Keep generated outputs in sibling Builds or the actual
# Steam library; do not change Lagomorph timings, user assets or guest
# readiness without tracing their real callers and failure boundaries.
"""Single real-system smoke/acceptance suite for CinterForge Terminal.

The Test phase consumes completed Setup, Build and Stage artifacts. Only
Mac performs native Minecraft hosting checks; foreign targets verify owner
inputs without repeating a server under Wine/QEMU. Bedrock acceptance uses the installed application's normal TestGrounds preparation
path with an isolated fixture. Personal saves are never used.
"""
from __future__ import annotations

# The only smoke-test source in this repository. See the policy below.

# =============================================================================
# =============================================================================
# ALL CINTERFORGE TERMINAL RELEASE/SMOKE TESTS GO IN THIS ONE FILE: host/lifecycle/test.py
#
# DO NOT create tests/, test_suite_*.py, JavaScript test harnesses, or any new
# test module. Do NOT run tests inside Setup, Build, Stage, or Publish. Setup
# provisions; Build compiles; Stage installs; Test is the ONLY phase that
# executes acceptance. Test assumes Setup, Build, Stage already completed.
#
# THIS IS A SMOKE TEST SUITE, NOT A COLLECTION OF MICRO-UNIT TESTS.
# Target 50 or FEWER meaningful tests; if the count ever reaches 75,
# CONSOLIDATE the suite back BELOW 50. In fact enforce <=50 at discovery.
# A smoke test can be dozens or hundreds of lines if it proves one whole
# end-to-end behavior. Better, fewer REAL tests are preferred. Do not add
# mocks, invented Docker replies, fake signing, fake installers, or simulated
# server startup in this release gate. Test actual staged artifacts, real
# platform binaries, real VM/Bash/VNC and real Bedrock, with hard failures.
#
# Any function required by Setup/Build/Stage belongs in production code for
# that lifecycle phase, NEVER in test.py. Keep source tests here, and run
# them only when the explicit Test phase begins. Preserve durable logs and
# fail when real dependencies are unavailable; do not silently skip work.
# =============================================================================
# =============================================================================

import hashlib
import os
import json
import platform
import shutil
from pathlib import Path
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone

REPO = Path(__file__).resolve().parents[2]
LINUXOS = REPO / 'host/linux'
# Run from the repository root; imports must not depend on a caller's cwd.
for directory in (str(REPO), str(LINUXOS)):
    if directory not in sys.path:
        sys.path.insert(0, directory)
from host.linux.build_linux import verify_shared_bootstrap
from host.linux.lifecycle import verify_guest

HERE = LINUXOS


def _run(command: list[str], **kwargs) -> subprocess.CompletedProcess:
    print('[CFOS LinuxKit Test] ' + ' '.join(map(str, command)), flush=True)
    return subprocess.run(command, check=True, **kwargs)


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def verify_staged_runtime_environment(root: Path, target: str) -> None:
    """Test the real installed Server runtime through Terminal's preview operations."""
    sys.path.insert(0, str(REPO / 'webapp'))
    from runtime.CinterForgeDevTools import runtime_if_context
    from runtime.CinterForgeCode import CinterForgeCodeWorkspace
    storage = root.parents[4]
    _, server, _ = runtime_if_context(root, storage)
    print('[RuntimeEnv Test] Verified native Inform toolchain', flush=True)
    builds = REPO.parent / 'Builds'
    old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
    with tempfile.TemporaryDirectory(prefix='TerminalStoryPreview-', dir=builds) as folder:
        fixture = Path(folder)
        script = fixture / 'preview.rive'
        script.write_text((server / 'cf/ifserver/resources/Dialogue/smoke.rive').read_text('utf-8'), encoding='utf-8')
        original = script.read_bytes()
        # The unsaved buffer includes an additional author-written trigger.
        text = script.read_text('utf-8') + '\n+ terminal preview probe {weight=50}\n- Unsaved preview works.\n'
        ni = fixture / 'story.ni'
        source = '"Preview" by CinterForge\nThe Lobby is a room. The Hall is a room. The Hall is north of the Lobby. The player is in the Lobby.\n'
        ni.write_text(source, encoding='utf-8')
        workspace = CinterForgeCodeWorkspace(storage, system=target)
        try:
            # Select only the disposable fixture in this in-memory owner. Never
            # persist over the installed author's workspace or edit their stories.
            workspace._select(str(fixture), 'folder')
            def call(operation, path='/preview.rive', **body):
                return workspace.operation({'operation':operation, 'path':path, **body})
            def require(condition, description):
                if not condition:
                    raise RuntimeError('Terminal preview acceptance failed: ' + description)
            preview = call('inform7-preview', '/story.ni', text=source)
            model = preview['outline']
            require(list(preview['bindings']['tabs']) == ['People','Places','Things','Actions','Rules','Scenes','Scoring','Walkthrough','World'], 'Nine Story inspector tabs')
            require(model['start']['room'] == 'Lobby' and any(e['from']=='Lobby' and e['to']=='Hall' and e['direction']=='north' for e in model['exits']), 'Inform authored topology')
            require(model['compiler_resolved'] is False, 'Inform preview must not claim compiler validation')
            a = call('rive-preview-open', text=text)['session']
            def reply(session, message):
                return call('rive-preview-reply', session=session, message=message)['reply']
            require('ada' in reply(a, 'My name is Ada').casefold(), 'Standard Brain greeting')
            require('ada' in reply(a, 'What is my name?').casefold(), 'Standard Brain memory')
            require(reply(a, 'terminal preview probe') == 'Unsaved preview works.', 'unsaved authored script')
            require(reply(a, 'cinter remember alpha') == 'Stored.' and reply(a, 'cinter recall') == 'alpha', 'authored conversation memory')
            b = call('rive-preview-open', text=text)['session']
            require('grace' in reply(b, 'My name is Grace').casefold(), 'second preview session')
            require('grace' in reply(b, 'What is my name?').casefold() and 'ada' in reply(a, 'What is my name?').casefold(), 'isolated sessions')
            call('rive-preview-close', session=a)
            try:
                reply(a, 'What is my name?')
            except ValueError:
                pass
            else:
                raise RuntimeError('Closed conversation session remained accessible')
            call('rive-preview-close', session=b)
            require(script.read_bytes() == original and ni.read_text('utf-8') == source, 'preview must not edit source')
        finally:
            workspace.close()
            if old_assets is None: os.environ.pop('CINTERFORGE_ASSETS_ROOT', None)
            else: os.environ['CINTERFORGE_ASSETS_ROOT'] = old_assets
    print('[RuntimeEnv Test] PASS Terminal Inform source preview and real RiveScript conversations, unsaved buffer, independent sessions, close', flush=True)


def verify_staged_asset_modules(app: Path, target: str, release: str) -> None:
    """Verify this platform's installed Assets code against current authored source.

    Called only during Test. A Mac-only Build/Stage cannot refresh Linux or
    Windows, so cross-target source freshness belongs to each target's Test.
    A full `Cinter test all` still verifies all three targets individually.
    """
    from host.lifecycle.universal_package import FOUR_ARCH, RETIRED_TERMINAL_WEBAPP

    if target not in ('mac', 'linux', 'win'):
        raise ValueError(f'Assets installed-source test has no target {target!r}')
    embedded = (app / 'Contents/Resources/Builds' if target == 'mac'
                else app / 'Builds')
    service = embedded / 'Python/Host' / target / FOUR_ARCH[target] / release / 'webapp'
    for relative in (
        'runtime/assets/CinterForgeAssetCloudflare.py',
        'runtime/assets/CinterForgeAssetViews.py',
        'runtime/CinterForgeCommands.py',
        'runtime/assets/asset_gallery.py',
        'client/asset/CinterForgeAssetTabs.js',
    ):
        source = REPO / 'webapp' / relative
        installed = service / relative
        if not source.is_file() or source.is_symlink():
            raise RuntimeError('Authored Assets runtime missing or unsafe: ' + str(source))
        if not installed.is_file() or installed.is_symlink():
            raise RuntimeError(f'{target} Assets runtime missing from installed app: {installed}; '
                               f'run ./Cinter build {target} and ./Cinter stage {target}')
        if _sha256(installed) != _sha256(source):
            raise RuntimeError(f'{target} Assets runtime in installed app is stale: {installed}; '
                               f'run ./Cinter build {target} and ./Cinter stage {target}')
    for relative in RETIRED_TERMINAL_WEBAPP:
        if (service / relative).exists():
            raise RuntimeError("Obsolete Terminal worlds page is still installed: " + relative)
    from host.lifecycle.craftmaster_dependency import craftmaster_minecraft_files
    for relative, source in craftmaster_minecraft_files(embedded / 'CinterForgeCraftMaster' / target / 'data').items():
        installed = service / relative
        if installed.is_symlink() or not installed.is_file() or _sha256(installed) != _sha256(source):
            raise RuntimeError(f'{target} installed CraftMaster owner resource mismatch: {relative}')
    # Voxel is a mandatory real browser payload, not a button-only feature.
    # Verify the actual installed web runtime, bridge and service worker at
    # the exact path served by /blockbench/ in the installed Python host.
    voxel = service / 'data/asset_engine/voxel'
    for relative in ('index.html', 'dist/bundle.js',
                     'cinterforge/cinterforge_bridge.js', 'service_worker.js'):
        packaged = voxel / relative
        if packaged.is_symlink() or not packaged.is_file() or packaged.stat().st_size == 0:
            raise RuntimeError(f'{target} CinterForge Voxel editor missing from installed app: '
                               f'{packaged}; run ./Cinter setup all, build {target}, stage {target}')
    index = (voxel / 'index.html').read_text(encoding='utf-8')
    if 'cinterforge/cinterforge_bridge.js' not in index:
        raise RuntimeError(f'{target} CinterForge Voxel has no installed Save Back bridge')
    print(f'[TEST STAGE] PASS {target} installed Assets and CinterForge Voxel are staged', flush=True)


def verify_staged_zeroconf_library(app: Path, target: str, release: str) -> None:
    """Verify the retail ctypes dependency at its exact installed lookup path.

    Build's inventory and Stage's receipt already verify its SHA-256; this
    additional Test gate catches a packaging omission before retail launch.
    """
    if target not in ('linux', 'win'):
        raise ValueError('Retail Zeroconf check requires Linux or Windows')
    arch = 'x64'
    filename = ('CinterForgePythonHost.dll' if target == 'win'
                else 'libCinterForgePythonHost.so')
    component = 'bin' if target == 'win' else 'lib'
    required = (app / 'Builds/Python/Host' / target / arch / release /
                component / filename)
    if required.is_symlink() or not required.is_file():
        raise RuntimeError(f'{target} retail Zeroconf library missing: {required}; '
                           f'run ./Cinter build {target} and ./Cinter stage {target}')
    magic = b'MZ' if target == 'win' else b'\x7fELF'
    with required.open('rb') as stream:
        if stream.read(len(magic)) != magic:
            raise RuntimeError(f'{target} retail Zeroconf library is not a native {target} binary: '
                               + str(required))
    print(f'[TEST STAGE] PASS {target} retail Zeroconf native library: {required}', flush=True)


def verify_staged_java_runtime(builds: Path, app: Path, target: str, release: str):
    """Check the installed adapter and owner-pinned Java inputs, without hosting.

    CraftMaster owns the server; Terminal must consume the exact verified owner
    payload. Never start a foreign JVM to certify its native Windows/Linux UI.
    """
    from host.lifecycle.craftmaster_dependency import verify_embedded_craftmaster
    from host.lifecycle.universal_package import FOUR_ARCH
    from webapp.runtime.CinterForgeJava import _verified_owner
    binary = verify_embedded_craftmaster(app, target)
    data = binary.parent.parent / 'data'
    owner = _verified_owner(data)
    cm = owner.provider(data)
    root = builds / 'CinterForgeCraftMaster/Server/Java'
    java, jar = owner.ensure_runtime(root, cm, target=target,
                               arch=owner.native_target()[1] if target == 'mac' else 'x64',
                               offline=True, setup_mac_builds=builds if target == 'mac' else None)
    embedded = app / 'Contents/Resources/Builds' if target == 'mac' else app / 'Builds'
    service = embedded / 'Python/Host' / target / FOUR_ARCH[target] / release / 'webapp'
    for name in ('runtime/CinterForgeJava.py', 'bedrock_status_bridge/manifest.json',
                 'bedrock_status_bridge/scripts/main.js', 'bedrock_status_bridge/items/terminal.json'):
        source = REPO/'webapp'/name if name.startswith('runtime/') else data/name
        installed = service/name
        if installed.is_symlink() or not installed.is_file() or _sha256(installed) != _sha256(source):
            raise RuntimeError('Stale staged Java/communications asset: '+name)
    print(f'[JAVA TEST] PASS {target} installed adapter, owner controller, pinned offline JDK and server JAR', flush=True)
    return binary, data, java, jar, embedded


def run_staged_java_smoke(builds: Path, app: Path, target: str, release: str) -> dict:
    """One native Mac Java readiness/console/shutdown check, not three owner tests.

    Foreign hosts receive verified Stage/owner-input checks only. Actual native
    Windows/Linux Java hosting and GUI acceptance remain target-host work.
    """
    import uuid
    from host.lifecycle.craftmaster_dependency import server_test_fixture
    if target != 'mac' or platform.system() != 'Darwin':
        raise RuntimeError('Native Java hosting smoke requires the Mac producer')
    binary, data, java, jar, embedded = verify_staged_java_runtime(builds, app, target, release)
    root = builds / 'CinterForgeCraftMaster/Server/Java'
    scratch = builds/'Acceptance/CinterForgeTerminal/Java'/target/uuid.uuid4().hex
    fixture, provenance = server_test_fixture(builds)
    scratch.mkdir(parents=True)
    world = scratch/'CinterForge TestGrounds'
    shutil.copytree(fixture/'Java', world)
    logs = builds/'Logs/CinterForgeTerminal/JavaAcceptance'/target/scratch.name
    logs.mkdir(parents=True)
    common = ['--world',str(world),'--data-dir',str(data),'--server-root',str(root),
              '--java',str(java),'--server-jar',str(jar)]
    python = embedded/'Python/Environments/mac/arm64/cinterterminalenv/bin/python'
    command = [str(python),'-B',str(data/'java_server.py'),'serve',*common,'--check']
    from host.windows.windows_environment import _run as streamed_run
    print('[JAVA SMOKE] Checking native server readiness; log: ' + str(logs/'serve.log'), flush=True)
    result = streamed_run(command,cwd=scratch,timeout=900,quiet=True,output_log=logs/'serve.log')
    if result.returncode:
        print((result.stdout or '')[-4000:], flush=True)
        print('[JAVA SMOKE] FAILED; full log: ' + str(logs/'serve.log'), flush=True)
    result.check_returncode()
    report = {'status':'PASS','target':target,'world':str(world),
              'source':provenance['source'], 'fixture_mcworld_sha256':provenance['mcworld_sha256'],
              'binary_sha256':_sha256(binary), 'checks':['server-ready','console-list','clean-shutdown']}
    (logs/'JavaSmoke.json').write_text(json.dumps(report,indent=2)+'\n',encoding='utf-8')
    print('[JAVA SMOKE] PASS '+target+' '+str(logs/'JavaSmoke.json'),flush=True)
    shutil.rmtree(scratch)
    return report


def test_linuxkit(repo: Path, *, offline: bool = False) -> None:
    """Exercise the installed application using an isolated TestGrounds fixture."""
    repo = repo.resolve()
    if not (repo / 'Cinter').is_file():
        raise RuntimeError(f'Expected CinterForgeTerminal checkout: {repo}')
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise RuntimeError('CFOS LinuxKit Bedrock/Rosetta Test requires Apple Silicon macOS')
    from host.linux.bedrock_consent import require_bedrock_eula
    from host.lifecycle.craftmaster_dependency import server_test_fixture
    from host.lifecycle.unpacked_release import status_four
    from host.lifecycle.universal_package import APP_ROOTS, FOUR_ARCH, HOST_RELEASE
    root = repo.parent / 'Builds'
    require_bedrock_eula(root, 'mac')
    verify_shared_bootstrap(repo, require_launcher=False)
    guest = verify_guest()
    fixture, provenance = server_test_fixture(root)
    location = status_four(root)['targets']['mac']
    if not location['steam_receipt_matches']:
        raise RuntimeError('Bedrock acceptance requires the verified installed Mac app')
    embedded = Path(location['steam_root']) / APP_ROOTS['mac'] / 'Contents/Resources/Builds'
    service = embedded / 'Python/Host' / 'mac' / FOUR_ARCH['mac'] / HOST_RELEASE / 'webapp'
    pack = service / 'bedrock_status_bridge'
    for asset in ('manifest.json', 'scripts/main.js', 'items/terminal.json'):
        if _sha256(pack / asset) != _sha256(embedded / 'CinterForgeCraftMaster/mac/data/bedrock_status_bridge' / asset):
            raise RuntimeError('Stale staged communications asset: ' + asset)
    for asset in ('CinterForgeBedrock.py', 'CinterForgeCommands.py', 'CinterForgeHTTPRoutes.py', 'CinterForgeSessions.py'):
        if _sha256(service / 'runtime' / asset) != _sha256(repo / 'webapp/runtime' / asset):
            raise RuntimeError('Stale staged TestGrounds runtime: ' + asset)
    python = embedded / 'Python/Environments/mac/arm64/cinterterminalenv/bin/python'
    receipt = root / 'Logs/CinterForgeTerminal/linuxkit-bedrock-acceptance.json'
    receipt.parent.mkdir(parents=True, exist_ok=True)
    evidence = {'schema': 'cinterforge.cfos.linuxkit-bedrock-test.v1',
                'bootstrap_sha256': {name: _sha256(guest / name) for name in
                    ('cinter-bds-kernel', 'cinter-bds-initrd.img', 'cinter-bds-cmdline', 'CinterBDSVM')},
                'status': 'failed', 'checked_at': datetime.now(timezone.utc).isoformat(),
                'test': 'real-official-bedrock-rosetta-nethernet-console-stop',
                'world': {'name': provenance['name'], 'source': provenance['source'],
                          'mcworld_sha256': provenance['mcworld_sha256']}}
    try:
        with tempfile.TemporaryDirectory(prefix='TestGrounds-', dir=receipt.parent) as temp:
            result = Path(temp) / 'InstalledWorld.json'
            helper = ('import sys; from pathlib import Path; '
                      'sys.path.append(sys.argv[1]); '
                      'from host.lifecycle.test import _test_disposable_testgrounds; '
                      '_test_disposable_testgrounds(*map(Path, sys.argv[2:]))')
            _run([str(python), '-B', '-u', '-c', helper, str(repo), str(embedded),
                  str(root), str(fixture / 'fixture.json'), str(result)], cwd=service)
            evidence['installed_bedrock'] = json.loads(result.read_text('utf-8'))
        evidence['status'] = 'passed'
    except Exception as exc:
        evidence['error'] = str(exc)
        raise
    finally:
        receipt.write_text(json.dumps(evidence, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    print(f'[CFOS LinuxKit Test] Evidence: {receipt}', flush=True)
    print('[BEDROCK TEST] PASS disposable TestGrounds; native Rosetta, NetherNet, list, stop, exit verified', flush=True)


def _test_disposable_testgrounds(embedded: Path, builds: Path, fixture_receipt: Path, result: Path) -> None:
    """Run the real staged runtime without discovering or modifying playable saves."""
    import uuid
    from runtime.CinterForgeBedrock import CinterForgeBedrockManager
    from host.lifecycle.craftmaster_dependency import craftmaster_bedrock_module, server_test_fixture
    fixture, receipt = server_test_fixture(builds)
    if fixture_receipt != fixture / 'fixture.json':
        raise RuntimeError('Unexpected acceptance fixture path')
    entry = receipt['catalog_entry']
    folder = entry['folder']
    if not isinstance(folder, str) or Path(folder).name != folder or folder in ('', '.', '..'):
        raise RuntimeError('Unsafe fixture folder')
    # A unique application ID gives the acceptance process and its native
    # watchdog a separate Run root. The official package cache is test-owned.
    normal = CinterForgeBedrockManager(embedded, 'mac', user_install=True)
    if normal._live_session_locked()[0] is not None:
        raise RuntimeError('Stop the installed Bedrock server before native Bedrock acceptance')
    previous = os.environ.get('CPH_APP_ID')
    os.environ['CPH_APP_ID'] = 'CinterForgeAcceptance-' + uuid.uuid4().hex[:20]
    manager = CinterForgeBedrockManager(embedded, 'mac', user_install=True)
    try:
        with tempfile.TemporaryDirectory(prefix='Bedrock-', dir=fixture.parent) as temp:
            scratch = Path(temp)
            saves = scratch / 'Saves'
            source = saves / folder
            shutil.copytree(fixture / 'Java', source)
            # Isolate policy, access records, logs and discovery as well as
            # the world. The official package cache is also test-owned.
            manager.root = scratch / 'Server'
            manager.curated_worlds = manager.root / 'CuratedWorlds'
            manager.package_dir = fixture.parent / 'BedrockPackages' / manager.target
            manager.package = manager.package_dir / 'current'
            manager.logs_root = builds / 'Logs/CinterForgeTerminal/BedrockAcceptance' / manager.app
            manager.install_log = manager.logs_root / 'bedrock-install.log'
            manager.properties = type(manager.properties)(manager.root, manager.run_root, manager.package)
            manager.access = type(manager.access)(manager.root, manager.run_root,
                live=lambda: manager._live_session_locked()[0] is not None,
                send=manager._access_send, event=manager._access_event,
                command=manager._bridge_host_command)
            manager._java_world_roots = lambda: [saves]
            manager._java_saves_destination = lambda: saves
            manager._default_world_roots = lambda: []
            java = next(item for item in manager.list_java_worlds() if Path(item['path']) == source)
            export = manager.java_world_export_name(java)
            data = source / 'CinterForge'
            relative = 'CinterForge/Worlds/' + export + '/' + export + '.mcworld'
            archive = source / relative
            archive.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(fixture / 'TestGrounds.mcworld', archive)
            # These receipts describe only the copy of Setup's verified fixture,
            # never any installed or reconverted player world.
            (data / 'InstalledPublication.json').write_text(json.dumps({
                'schema': 'cinterforge.craftmaster.java-install.v1', 'world': receipt['name'],
                'channel': 'beta', 'folder': folder, 'sha256': entry['sha256'],
                'java_files': receipt['java_files']}), encoding='utf-8')
            (data / 'PublishedPackage.json').write_text(json.dumps({
                'schema': 'cinterforge.craftmaster.java-package.v1', 'world': receipt['name'],
                'folder': folder, 'conversion_export': export,
                'files': {relative: {'sha256': receipt['mcworld_sha256']}}}), encoding='utf-8')
            if not (normal.accepted() or craftmaster_bedrock_module(builds, 'CinterForgeLifecycleBedrock').CinterForgeLifecycleBedrock(builds, 'mac').accepted()):
                raise PermissionError('Bedrock EULA consent missing; rerun interactive Setup')
            manager.accept(True)
            cached = builds / 'CinterForgeCraftMaster/Server/Bedrock/Downloads/bedrock-server-linux.zip'
            try:
                state = manager.prepare_testgrounds(java, verify_server=True, server_archive=cached,
                                                    progress=lambda line: print(line, flush=True))
                proof = state['testgrounds']
                if (proof['archive_sha256'] != receipt['mcworld_sha256'] or not proof['graceful_stop'] or
                        not proof['native_server_verified'] or state['running']):
                    raise RuntimeError('Disposable TestGrounds native acceptance proof incomplete')
                result.write_text(json.dumps({'source_world': state['source_world'], 'active_world': state['active_world'],
                    'mcworld_sha256': proof['archive_sha256'], 'fixture': proof['fixture'],
                    'fixture_previously_installed': state['fixture_previously_installed']}, indent=2) + '\n', encoding='utf-8')
            finally:
                if manager._live_session_locked()[0] is not None:
                    manager.stop()
    finally:
        # Never remove a Run directory if its native VM has not stopped.
        if manager._live_session_locked()[0] is None and manager.run_root.is_dir():
            shutil.rmtree(manager.run_root)
        if previous is None:
            os.environ.pop('CPH_APP_ID', None)
        else:
            os.environ['CPH_APP_ID'] = previous


GUEST_SCHEMA = 'cinterforge.terminal.guest-test-acceptance.v1'
GUEST_CHECKS = ('linux_vm', 'linux_guest', 'linux_bash', 'linux_vnc',
          'windows_guest', 'windows_bash', 'windows_vnc', 'shutdown')


def run_managed_guest_acceptance(builds: Path, *, require_msi: bool = False) -> dict:
    # The Test stage runs actual VM/Bash/VNC acceptance after Stage; however
    # Lifecycle never imports the application HTTP server; leave environment
    # overrides only for the duration of actual guest acceptance.
    keys = ('CINTER_BUILDS_ROOT', 'CINTER_TERMINAL_RUNTIME_MODE')
    previous = {key: os.environ.get(key) for key in keys}
    try:
        return _run_with_guest_test_environment(builds, require_msi=require_msi)
    finally:
        for key, value in previous.items():
            if value is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = value


def _run_with_guest_test_environment(builds: Path, *, require_msi: bool = False) -> dict:
    from host.lifecycle.CinterForgeLifecycleVM import CinterForgeLifecycleVM
    from host.lifecycle.CinterForgeLifecycleGuests import (
        CinterForgeLifecycleGuestShell, _image_archive, _docker_call,
        _start_guest_locked, _lifecycle_guest_shell_command,
        _verify_persistent_guest_shell)
    vm = CinterForgeLifecycleVM(builds)
    builds = builds.resolve(strict=True)
    if builds.name != 'Builds':
        raise RuntimeError('Guest runtime acceptance must use the existing sibling Builds')
    if platform.system() != 'Darwin':
        raise RuntimeError('Managed macOS Linux/Windows guest acceptance requires a Mac producer')
    sdk = builds / 'Toolchains'
    # Setup has already provisioned these inputs. Test must not install them.
    required = ('mac/env/bin/colima', 'mac/env/bin/docker', 'mac/lima/bin/limactl',
                'Windows/MSYS2/usr/bin/bash.exe')
    missing = [part for part in required if not (sdk / part).is_file()]
    if missing:
        raise RuntimeError('Test missing Setup-provisioned guest runtime inputs: ' + ', '.join(missing))
    os.environ['CINTER_BUILDS_ROOT'] = str(builds)
    os.environ['CINTER_TERMINAL_RUNTIME_MODE'] = 'developer'
    workspace = builds.parent
    env = vm.environment(sdk)
    # Use the same isolated Docker socket in the lifecycle's real
    # persistent Bash environment; no runtime service import is needed. The same selector must serve
    # Docker management and both long-lived PTYs; no mocked Docker context.
    shell_env = {key: env[key] for key in ('HOME', 'COLIMA_HOME', 'LIMA_HOME',
                                           'COLIMA_CACHE_HOME', 'DOCKER_CONFIG',
                                           'XDG_CONFIG_HOME', 'XDG_CACHE_HOME',
                                           'DOCKER_HOST', 'TMPDIR', 'PATH')}
    if (shell_env.get('DOCKER_HOST') != env.get('DOCKER_HOST') or
            'DOCKER_CONTEXT' in shell_env):
        raise RuntimeError('Managed guest Bash environment must inherit the '
                           'actual t Docker socket, never a Docker context')
    logs = builds / 'Logs/CinterForgeTerminal'
    logs.mkdir(parents=True, exist_ok=True)
    receipt = logs / 'guest-connections-test.json'
    transcript = logs / 'guest-connections-test.log'
    state = {'schema': GUEST_SCHEMA, 'status': 'failed', 'checks': {key: 'not-run' for key in GUEST_CHECKS},
             'timestamp': time.time(), 'sdk': str(sdk), 'logs': str(transcript)}
    shells: list[CinterForgeLifecycleGuestShell] = []
    owns_vm = False

    def passed(check: str) -> None:
        state['checks'][check] = 'passed'
        with transcript.open('a', encoding='utf-8') as fp:
            fp.write('[TEST GUEST] PASS ' + check + '\n')
        print('[TEST GUEST] PASS ' + check, flush=True)

    transcript.write_text('Test real guest / Bash / VNC acceptance\n', encoding='utf-8')
    try:
        with vm.managed_vm_lock(env):
            if vm.native_owner_active(env):
                raise RuntimeError('An active native Terminal owns this VM; '
                                   'Test must not adopt or stop its running connections')
            # No live app owns this profile; Test accepts cleanup
            # responsibility even if VM startup fails halfway.
            owns_vm = True
            # Lifecycle owns a separate copy of the existing behavior.
            docker = vm.ensure_docker_locked(sdk, env, workspace)
            passed('linux_vm')
            if require_msi:
                from host.windows.msi_installer import _check_tools, test as test_msi
                try:
                    _check_tools(builds)
                    print('[WINDOWS MSI TEST] Reusing verified compiler/registration receipt', flush=True)
                except RuntimeError:
                    # Reuse the currently owned x64 daemon, before starting
                    # the interactive guests. No nested backend/VM lifetime.
                    selectors = ('DOCKER_CONTEXT', 'DOCKER_TLS_VERIFY', 'DOCKER_CERT_PATH')
                    saved = {key: os.environ.get(key) for key in (*shell_env, *selectors)}
                    try:
                        for key in selectors:
                            os.environ.pop(key, None)
                        os.environ.update(shell_env)
                        test_msi(builds)
                        _check_tools(builds)
                    finally:
                        for key, value in saved.items():
                            if value is None:
                                os.environ.pop(key, None)
                            else:
                                os.environ[key] = value
            for kind, label in (('linux', 'linux'), ('win', 'windows')):
                _image_tar, image = _image_archive(sdk, kind)
                present = _docker_call(docker, env, 'image', 'inspect', image)
                if present.returncode:
                    raise RuntimeError('Test cannot load/provision a missing guest OCI image: ' +
                                       image + '; rerun Setup')
                _start_guest_locked(sdk, env, docker, kind, workspace)
                # Existing pinned OCI image exercises the real guest's Bash and
                # activated and checked its actual VNC and noVNC endpoints.
                passed(label + '_guest')
                passed(label + '_vnc')
                session = CinterForgeLifecycleGuestShell(
                    _lifecycle_guest_shell_command(sdk, kind, workspace),
                    env=shell_env, working_directory=workspace,
                    output_log=logs / ('guest-test-' + kind + '-bash.log'))
                shells.append(session)
                _verify_persistent_guest_shell(session, kind)
                passed(label + '_bash')
    except BaseException as error:
        state['error'] = str(error)
        with transcript.open('a', encoding='utf-8') as fp:
            fp.write('[TEST GUEST] FAIL ' + repr(error) + '\n')
        raise
    finally:
        for session in reversed(shells):
            try:
                session.close()
            except Exception as error:
                state['cleanup_error'] = str(error)
        # Even if VM startup fails half-way, this is a dedicated Test-owned
        # t profile. Stop only its verified labeled containers, then the VM.
        if owns_vm:
            try:
                vm.stop(sdk)
                status = subprocess.run([str(sdk / 'mac/env/bin/colima'), 'status', vm.profile],
                                        capture_output=True, text=True, env=env, timeout=25)
                if status.returncode == 0:
                    raise RuntimeError('Test-owned runtime VM remains running after cleanup')
                passed('shutdown')
            except Exception as error:
                state['cleanup_error'] = str(error)
                with transcript.open('a', encoding='utf-8') as fp:
                    fp.write('[TEST GUEST] FAIL shutdown: ' + str(error) + '\n')
        if state['checks']['shutdown'] == 'passed' and all(v == 'passed' for v in state['checks'].values()):
            state['status'] = 'passed'
        receipt.write_text(json.dumps(state, indent=2, sort_keys=True) + '\n', encoding='utf-8')
    if state['status'] != 'passed':
        raise RuntimeError('Managed guest Test acceptance failed; see ' + str(receipt))
    return state





# =============================================================================
# RELEASE SMOKE CHECKS (READ THE ACTUAL BUILT/STAGED ARTIFACTS; NO MOCKING)
# =============================================================================

import unittest


class RepositoryContractSmoke(unittest.TestCase):
    """Release source checks with no monkeypatching or synthetic Docker state."""

    def test_01_single_root_smoke_file(self):
        """All repository smoke tests are physically here, not merely excluded."""
        self.assertTrue((REPO / 'host/lifecycle/test.py').is_file())
        self.assertFalse((REPO / 'tests').exists(), 'Legacy tests directory must be deleted')
        other = [str(x.relative_to(REPO)) for x in REPO.rglob('test_suite_*.py')]
        self.assertFalse(other, 'Obsolete regression modules remain: ' + repr(other[:5]))

    def test_02_actual_runtime_sources_parse(self):
        """Check every maintained production Python source without executing Setup."""
        import ast
        for root in (REPO / 'host', REPO / 'webapp'):
            for path in root.rglob('*.py'):
                if '__pycache__' in path.parts:
                    continue
                with self.subTest(source=str(path.relative_to(REPO))):
                    ast.parse(path.read_text(encoding='utf-8'), filename=str(path))
        ast.parse((REPO / 'Cinter').read_text(encoding='utf-8'), filename='Cinter')
        # The actual authored icon can be RGBA16; the Windows generator must
        # decode it without changing the source PNG or requiring Pillow.
        from host.mac.mac_app import _rgba_png, _icon_source
        width, height, rgba = _rgba_png(_icon_source())
        self.assertGreaterEqual(width, 16)
        self.assertGreaterEqual(height, 16)
        self.assertEqual(len(rgba), width * height * 4)
        # Classic Mac uses the same authored icon, composited onto white.
        from host.infinitemac.launcher_setup import _png_rgb
        classic_width, classic_height, rgb = _png_rgb(_icon_source())
        self.assertEqual((classic_width, classic_height), (width, height))
        expected = bytes((rgba[i + c] * rgba[i + 3] + 255 * (255 - rgba[i + 3]) + 127) // 255
                         for i in range(0, len(rgba), 4) for c in range(3))
        self.assertEqual(rgb, expected)
        card_width, card_height, card = _png_rgb(REPO / 'webapp/cards/GameCard.png')
        self.assertEqual(len(card), card_width * card_height * 3)

    def test_03_authored_json_manifests(self):
        """Parse every operational Terminal manifest from the delivered repo."""
        for path in (REPO / 'webapp').rglob('*.json'):
            with self.subTest(manifest=path.name):
                data = json.loads(path.read_text(encoding='utf-8'))
                self.assertIsNotNone(data)
        for name in ('webapp/data/projects.example.json', 'webapp/data/powershell.packages.example.json'):
            with self.subTest(manifest=name):
                self.assertIsNotNone(json.loads((REPO / name).read_text()))

    def _example_assets(self, assets):
        """Use the real staged CraftMaster distribution; external Assets stays empty."""
        from unittest.mock import patch
        from runtime.CinterForgeStoryFolders import lobby_members
        import platform
        target = {'Darwin':'mac','Linux':'linux','Windows':'win'}[platform.system()]
        stage = REPO.parent/'Builds/CinterForgeCraftMaster/Stage'/target
        lobby_members(stage)
        binary = stage/'bin'/('CinterForgeCraftMaster.exe' if target == 'win' else 'CinterForgeCraftMaster')
        resolver = patch('runtime.CinterForgeCommands._packaged_craftmaster', return_value=binary)
        resolver.start()
        self.addCleanup(resolver.stop)
        return stage

    def test_04a_fixed_application_menus_and_recent_stories(self):
        """The native and HTML application menus share a fixed catalog; retain five Stories."""
        sys.path.insert(0, str(REPO / 'webapp'))
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
        self.addCleanup(lambda: os.environ.pop('CINTERFORGE_ASSETS_ROOT', None) if old_assets is None else os.environ.__setitem__('CINTERFORGE_ASSETS_ROOT', old_assets))
        catalog = {g['name']:g['items'] for g in json.loads((REPO/'webapp/data/application_menus.json').read_text('utf-8'))}
        self.assertTrue({'Story','Services'} <= catalog.keys())
        self.assertFalse({'Macintosh','BeOS','NeXTSTEP','LAN','Go','Run'} & catalog.keys())
        self.assertEqual([i['title'] for i in catalog['Machines']], ['Terminals','Macintosh','BeOS','NeXTSTEP','LAN'])
        self.assertTrue(all(isinstance(i['children'],list) for i in catalog['Machines']))
        for view in ('webapp/index.html','webapp/views/discord.html'):
            html=(REPO/view).read_text('utf-8')
            self.assertEqual(html.count('id="code-menu-zone"'),1)
            self.assertNotIn('id="terminal-menus"',html)
            self.assertIn('data-html-menus="show"',html)
            self.assertIn('data-code-wrapper-hidden="false"',html)
        css=(REPO/'webapp/css/terminal.css').read_text('utf-8')
        self.assertIn('html[data-html-menus="hide"] #terminal-overlay > .terminal-titlebar',css)
        self.assertNotIn('html[data-cinter-platform="mac"] #code-menu-zone',css)
        services = catalog['Services']
        self.assertEqual([(i['key'], i['enabled']) for i in services if 'key' in i], [('d',False),('u',False)])
        self.assertEqual([i['title'] for i in services if i.get('enabled')], ['Configure'])
        self.assertEqual([i['title'] for i in catalog['Story'] if i.get('enabled')], ['Projects Folder…','Assets Folder…'])
        # Execute the actual menu router: a guest action must dispatch once
        # even when it first has to open or focus the Code workbench.
        node = shutil.which('node') or str(REPO.parent / 'Builds/Toolchains/mac/env/bin/node')
        cases = r"""
const assert=require('node:assert/strict');
let active=false, calls=[], dialogs=[];
const state={terminalActionEnabled:()=>true,codeIsActive:()=>active,
  codeOwnerId:'owner',codeReady:true,tabs:[],
  openSession:async profile=>{calls.push(['open',profile]);active=true;},
  activateTab:async tab=>{calls.push(['focus',tab.profileId]);active=true;},
  sendCodeCommand:(type,data)=>{calls.push([type,data.command]);return true;},
  applicationDialog:(title,message)=>dialogs.push([title,message])};
global.window={CinterForgeClientState:state};
require(process.argv[1]);
(async()=>{
  await window.CinterTerminalNewTab('linux');
  assert.deepEqual(calls,[['open','codeoss'],['vscode-command','cinterforge.newLinuxTerminal']]);
  calls=[];
  await window.CinterTerminalNewTab('win');
  assert.deepEqual(calls,[['vscode-command','cinterforge.newWindowsTerminal']]);
  active=false;calls=[];state.tabs=[{profileId:'codeoss',closed:false}];
  await window.CinterTerminalNewTab('win');
  assert.deepEqual(calls,[['focus','codeoss'],['vscode-command','cinterforge.newWindowsTerminal']]);
  calls=[];state.sendCodeCommand=()=>false;
  await window.CinterTerminalNewTab('linux');
  assert.match(dialogs.pop()[1],/Cannot open Linux Bash/);
  active=false;calls=[];state.tabs=[];state.openSession=async()=>{};
  await window.CinterTerminalNewTab('linux');
  assert.deepEqual(calls,[]);
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
        result = subprocess.run([node, '-e', cases, str(REPO / 'webapp/client/CinterForgeLAN.js')], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        builds = REPO.parent / 'Builds'
        builds.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='TerminalStoryMenu-',dir=builds) as scratch:
            root = Path(scratch)
            projects = root/'InteractiveFiction/Projects'
            projects.mkdir(parents=True)
            for number in range(1,7):
                source = projects/f'STORY-Example-{number}'/'Source'
                source.mkdir(parents=True)
                (source/'story.ni').write_text(f'"Example {number}".\nA room is a room.\n',encoding='utf-8')
            workspace = CinterForgeCodeWorkspace(root,system='linux')
            assets = root/'Assets'; assets.mkdir(); (assets/'existing.txt').write_text('preserve')
            self._example_assets(assets)
            self.assertFalse(workspace.operation({'operation':'story-state'})['folders_ready'])
            with self.assertRaises(ValueError):
                workspace.operation({'operation':'application-command','args':['story','open','Example 1']})
            workspace.operation({'operation':'application-command','args':['story','folders','projects',str(projects)]})
            workspace.operation({'operation':'application-command','args':['story','folders','assets',str(assets)]})
            self.assertEqual(workspace.operation({'operation':'prepare-code'})['current']['name'],'Lets All Go to the Lobby')
            for number in range(1,7):
                workspace.operation({'operation':'application-command','args':['story','open',f'Example {number}']})
            restored = CinterForgeCodeWorkspace(root,system='linux')
            state = restored.operation({'operation':'story-state'})
            self.assertEqual(state['current']['name'],'Example 6')
            self.assertEqual([i['name'] for i in state['recent']],[f'Example {n}' for n in range(6,1,-1)])
            state = restored.operation({'operation':'application-command','args':['story','recent','3']})
            self.assertEqual(state['current']['name'],'Example 4')
            self.assertEqual(state['recent'][0]['name'],'Example 4')
            self.assertEqual(len(state['recent']),5)
            self.assertTrue(restored.operation({'operation':'application-command','args':['services','configure','cloudflare']})['not_implemented'])
            state = restored.operation({'operation':'application-command','args':['story','close']})
            self.assertIsNone(state['current'])
            self.assertEqual(len(state['recent']),5)

    def test_04b_offline_story_starter_folders(self):
        import base64
        """Seed the sealed Stage independently of external Assets."""
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        from runtime.CinterForgeStoryFolders import LOBBY, install_lobby, lobby_asset_members
        builds = REPO.parent/'Builds'; builds.mkdir(exist_ok=True)
        old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
        try:
            with tempfile.TemporaryDirectory(prefix='TerminalLobby-', dir=builds) as scratch:
                root = Path(scratch); assets = root/'Assets'; projects = root/'Projects'
                projects.mkdir(); assets.mkdir()
                source = self._example_assets(assets)
                from runtime.CinterForgeStoryFolders import lobby_members
                from unittest.mock import patch
                # Copy only the declared Lobby inputs, SDK, and pack metadata.
                stage = root/'Stage'
                receipt = json.loads((source/'manifest.json').read_text('utf-8'))
                members = lobby_members(source)
                names = ['data/Projects/'+LOBBY+'/'+name for name in members]
                names += ['data/'+pack+'/pack.mcmeta' for pack in ('java_object_datapack','java_object_resources')]
                names += ['data/'+pack+'/manifest.json' for pack in ('bedrock_status_bridge','bedrock_terminal_resources')]
                for name in names:
                    path=stage/name; path.parent.mkdir(parents=True,exist_ok=True); shutil.copy2(source/name,path)
                shutil.copytree(source/'data/Projects/RuntimeSDK',stage/'data/Projects/RuntimeSDK')
                receipt['files'] = {name:receipt['files'][name] for name in names}
                def seal():
                    receipt['files'] = {name:hashlib.sha256((stage/name).read_bytes()).hexdigest() for name in names}
                    (stage/'manifest.json').write_text(json.dumps(receipt))
                seal()
                resolver=patch('runtime.CinterForgeCommands._packaged_craftmaster',return_value=stage/'bin/CinterForgeCraftMaster')
                resolver.start(); self.addCleanup(resolver.stop)
                canonical=stage/'data/Projects'/LOBBY
                members=lobby_members(stage)
                world=json.loads((canonical/'Source/world.json').read_text('utf-8'))
                (canonical/'Source/.DS_Store').write_bytes(b'ignore')
                for name in ('Game/stale.json','Site/stale.json','Source/Intermediates/stale.json'):
                    path=canonical/name; path.parent.mkdir(parents=True,exist_ok=True); path.write_text('{}')
                (projects/'existing.txt').write_text('untouched'); (assets/'asset.txt').write_text('keep')
                (projects/'STORY-Other'/'Data').mkdir(parents=True)
                (projects/'STORY-Other'/'Data/keep.json').write_text('{}')
                workspace = CinterForgeCodeWorkspace(root, system='linux')
                state = workspace.operation({'operation':'application-command','args':['story','folders','projects',str(projects)]})
                self.assertEqual(state['installed'], [])
                self.assertFalse((projects/LOBBY).exists())
                state = workspace.operation({'operation':'application-command','args':['story','folders','assets',str(assets)]})
                self.assertEqual(state['installed'], ['Projects'])
                for name, (path, digest) in members.items():
                    self.assertEqual(hashlib.sha256((projects/LOBBY/name).read_bytes()).hexdigest(), digest)
                for name in ('Data/.DS_Store','Game','Site','Source/Intermediates'):
                    self.assertFalse((projects/LOBBY/name).exists())
                self.assertEqual(workspace.operation({'operation':'prepare-code'})['current']['name'], 'Lets All Go to the Lobby')
                sdk = stage/'data/Projects/RuntimeSDK'
                self.assertFalse((projects/'RuntimeSDK').exists())
                self.assertIn({'uri':'cinterforge:'+workspace.SDK_MOUNT,'name':'RuntimeSDK'}, workspace._workspace_folders())
                self.assertEqual(workspace._path(workspace.SDK_MOUNT+'/Manifest.json'), sdk/'Manifest.json')
                self.assertEqual(workspace.operation({'operation':'read-directory','path':workspace.SDK_MOUNT})['entries'][0]['type'], 'directory')
                with self.assertRaises(PermissionError):
                    workspace.operation({'operation':'delete','path':workspace.SDK_MOUNT+'/README.md'})
                from runtime.CinterForgeRuntimeSDK import retire_legacy_copy
                old = projects/'RuntimeSDK'
                shutil.copytree(sdk,old)
                self.assertTrue(retire_legacy_copy(projects)['changed'])
                self.assertFalse(old.exists())
                shutil.copytree(sdk,old)
                (old/'LocalNotes.txt').write_text('keep unrelated author file')
                self.assertFalse(retire_legacy_copy(projects)['changed'])
                self.assertEqual((old/'LocalNotes.txt').read_text(),'keep unrelated author file')
                self.assertEqual(workspace._path(workspace.SDK_MOUNT+'/Manifest.json'),sdk/'Manifest.json')
                # The virtual mount observes a new installed SDK without copying into Projects.
                readme = sdk/'README.md'
                readme.write_bytes(readme.read_bytes()+b'\nSDK update fixture')
                doc = json.loads((sdk/'Manifest.json').read_text())
                doc['files']['README.md'] = hashlib.sha256(readme.read_bytes()).hexdigest()
                (sdk/'Manifest.json').write_text(json.dumps(doc))
                self.assertEqual(base64.b64decode(workspace.operation({'operation':'read-file','path':workspace.SDK_MOUNT+'/README.md'})['data']),readme.read_bytes())
                self.assertEqual((projects/'existing.txt').read_text(), 'untouched')
                self.assertEqual((assets/'asset.txt').read_text(), 'keep')
                (projects/LOBBY/world['source']).write_text('user edit')
                self.assertEqual(workspace.operation({'operation':'prepare-code'})['installed'], [])
                self.assertEqual((projects/LOBBY/world['source']).read_text(), 'user edit')
                workspace = CinterForgeCodeWorkspace(root, system='linux')
                self.assertEqual((projects/LOBBY/world['source']).read_text(), 'user edit')
                original = (canonical/world['source']).read_text()
                (canonical/world['source']).write_text(original+'\n[Updated example revision]\n'); seal()
                stale = projects/LOBBY/'Game/obsolete.json'; stale.parent.mkdir(); stale.write_text('{}')
                self.assertEqual(workspace.operation({'operation':'prepare-code'})['installed'], [])
                self.assertEqual((projects/LOBBY/world['source']).read_text(), 'user edit')
                self.assertTrue(stale.exists())
                self.assertEqual((projects/'STORY-Other/Data/keep.json').read_text(),'{}')
                # Bad identity must fail before creating another seed.
                other = root/'OtherProjects'; other.mkdir()
                (canonical/'Source/world.json').write_text('{}'); seal()
                with self.assertRaisesRegex(ValueError, 'Invalid bundled Lobby'):
                    install_lobby(assets, other)
                self.assertFalse((other/LOBBY).exists())
                self.assertEqual(install_lobby(assets, projects), [])
                self.assertTrue((projects/LOBBY/world['source']).is_file())
        finally:
            if old_assets is None: os.environ.pop('CINTERFORGE_ASSETS_ROOT', None)
            else: os.environ['CINTERFORGE_ASSETS_ROOT'] = old_assets

    def test_04c_create_story_project(self):
        """Create, reopen and protect a real minimal Story on disk."""
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        builds = REPO.parent/'Builds'; builds.mkdir(exist_ok=True)
        old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
        try:
            with tempfile.TemporaryDirectory(prefix='TerminalNewStory-', dir=builds) as scratch:
                root = Path(scratch)
                projects = root/'Projects'; assets = root/'Assets'
                projects.mkdir(); assets.mkdir()
                (projects/'keep.txt').write_text('existing project library')
                (assets/'keep.txt').write_text('existing asset library')
                stage = self._example_assets(assets)
                workspace = CinterForgeCodeWorkspace(root, system='linux')
                def command(*args):
                    return workspace.operation({'operation':'application-command','args':list(args)})
                with self.assertRaises(ValueError): command('story','new','Adventure')
                command('story','folders','projects',str(projects))
                command('story','folders','assets',str(assets))
                self.assertTrue(command('story','new')['new_story'])
                for bad in ('../Outside','"quoted"','   '):
                    with self.assertRaises(ValueError): command('story','new',bad)
                state = command('story','new','My Adventure')
                self.assertEqual(state['workspace_action'],'reload')
                self.assertEqual(state['current']['name'],'My Adventure')
                project = projects/'STORY-My-Adventure'
                files = {str(p.relative_to(project)):p.read_bytes() for p in project.rglob('*') if p.is_file()}
                bundle = 'Source/My Adventure.inform/'
                source_entry = bundle+'Source/story.ni'
                self.assertEqual(set(files), {source_entry, bundle+'uuid.txt', bundle+'Settings.plist', *('Source/'+n+'.json' for n in ('world','people','places','things','layout','walkthrough','map','website','validation')), *('Source/WebsiteTheme/cards/'+kind+'Card.png' for kind in ('Person','Place','Thing','Story')), 'Source/WebsiteTheme/css/card-frames.css', *((p.relative_to(stage/'data/Projects/RuntimeSDK/Examples/StoryStarter').as_posix() if p.relative_to(stage/'data/Projects/RuntimeSDK/Examples/StoryStarter').parts[0] == 'Source' else 'Source/'+p.relative_to(stage/'data/Projects/RuntimeSDK/Examples/StoryStarter').as_posix()) for p in (stage/'data/Projects/RuntimeSDK/Examples/StoryStarter').rglob('*') if p.is_file() and p.name != '.DS_Store' and not p.name.startswith('._') and '__MACOSX' not in p.parts)})
                world=json.loads(files['Source/world.json']); layout=json.loads(files['Source/layout.json'])
                import plistlib, uuid
                self.assertEqual(world['source'], source_entry)
                self.assertEqual(plistlib.loads(files[bundle+'Settings.plist'])['IFOutputSettings']['IFSettingZCodeVersion'],256)
                uuid.UUID(files[bundle+'uuid.txt'].decode('ascii'))
                self.assertTrue((project/world['source']).is_file())
                self.assertEqual([p.relative_to(project).as_posix() for p in project.rglob('story.ni')], [source_entry])
                self.assertEqual(world['start_location_id'],json.loads(files['Source/places.json'])[0]['id'])
                self.assertEqual(layout['schema'],'cinterforge.world.layout.v2')
                self.assertEqual(layout['construction']['steps'],[{'fill':'platform'},'places','things','people'])
                self.assertEqual(layout['places']['lobby']['bounds_xz'],[-1,-1,1,1])
                self.assertEqual(world['start_location_id'],'lobby')
                self.assertIn(b'The Lobby is a room.',files[source_entry])
                self.assertIn(b'The location-key of the Lobby is "lobby".',files[source_entry])
                self.assertEqual(json.loads(files['Source/walkthrough.json']),['discover lobby','examine workstation','talk to vendor','give coin to vendor'])
                self.assertEqual(set(json.loads(files['Source/map.json'])['rooms']),{'lobby'})
                self.assertEqual(world['maximum_score'],5)
                self.assertEqual(world['initial_score'],1)
                self.assertEqual(json.loads(files['Source/people.json'])[0]['id'],'popcorn-vendor')
                self.assertIn(b'You win!',files[source_entry])
                self.assertEqual({row['id'] for row in json.loads(files['Source/things.json'])},{'gold-coin','popcorn','workstation'})
                self.assertEqual(files['Source/Sounds/Atlas.mp3'],(stage/'data/Projects/RuntimeSDK/Examples/StoryStarter/Source/Sounds/Atlas.mp3').read_bytes())
                with self.assertRaises(ValueError):
                    workspace.operation({'operation':'inform7-preview','path':'/Source/world.json','text':'A room.'})
                with self.assertRaises(ValueError):
                    workspace.operation({'operation':'inform7-preview','path':'/'+source_entry,'text':None})
                with self.assertRaises(FileExistsError): command('story','new','my adventure')
                self.assertEqual(files,{str(p.relative_to(project)):p.read_bytes() for p in project.rglob('*') if p.is_file()})
                self.assertFalse((project/'Source/JavaScript/CinterMinecraftAPI.js').exists())
                sdk = project/'Source/JavaScript/LegacyStory.js'
                legacy = project/'Data/LegacyStory.js'
                legacy.parent.mkdir(exist_ok=True)
                edited = b'var LegacyStory = {PlayerJoin: function(Event) {}};\n'
                legacy.write_bytes(edited)
                (project/'Data/Scripts').mkdir()
                helper = project/'Data/Scripts/Helper.js'
                helper.write_bytes(b'var Helper = {};\n')
                workspace._seed_runtime_sdk(project)
                self.assertEqual(sdk.read_bytes(), edited)
                self.assertFalse(legacy.exists())
                self.assertFalse(helper.exists())
                self.assertEqual((sdk.parent/'Helper.js').read_bytes(), b'var Helper = {};\n')
                legacy.write_bytes(b'conflicting edit')
                with self.assertRaisesRegex(ValueError, 'Conflicting Story JavaScript'):
                    workspace._seed_runtime_sdk(project)
                self.assertEqual(legacy.read_bytes(), b'conflicting edit')
                self.assertEqual(sdk.read_bytes(), edited)
                legacy.unlink()
                self.assertEqual((projects/'keep.txt').read_text(),'existing project library')
                self.assertEqual((assets/'keep.txt').read_text(),'existing asset library')
                reopened=CinterForgeCodeWorkspace(root,system='linux')
                self.assertEqual(reopened.operation({'operation':'prepare-code'})['current']['name'],'My Adventure')
                self.assertEqual(reopened.operation({'operation':'story-state'})['recent'][0]['name'],'My Adventure')
        finally:
            if old_assets is None: os.environ.pop('CINTERFORGE_ASSETS_ROOT',None)
            else: os.environ['CINTERFORGE_ASSETS_ROOT']=old_assets

    def test_04d_story_world_binding_state(self):
        """Persist an already selected inventory record, without modifying either library or save.

        Native inventory discovery belongs to the staged CraftMaster acceptance test.
        This source test exercises local persistence and rejection before discovery.
        """
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        builds = REPO.parent/'Builds'; builds.mkdir(exist_ok=True)
        old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
        try:
            with tempfile.TemporaryDirectory(prefix='TerminalWorldBinding-', dir=builds) as scratch:
                root = Path(scratch); projects = root/'Projects'; assets = root/'Assets'
                projects.mkdir(); assets.mkdir(); (assets/'keep.txt').write_text('asset')
                self._example_assets(assets)
                for name in ('One', 'Two'):
                    source = projects/f'STORY-{name}'/'Source'; source.mkdir(parents=True)
                    (source/'story.ni').write_text(f'"{name}".\nStarting Room is a room.\n')
                workspace = CinterForgeCodeWorkspace(root, system='linux')
                def command(*args):
                    return workspace.operation({'operation':'application-command','args':list(args)})
                command('story','folders','projects',str(projects))
                command('story','folders','assets',str(assets))
                command('story','open','One')
                with self.assertRaises(ValueError): command('story','bind',str(root/'missing'))
                bedrock = root/'Bedrock'; bedrock.mkdir(); (bedrock/'db').mkdir()
                (bedrock/'level.dat').write_bytes(b'not a Java save')
                with self.assertRaises(ValueError): command('story','bind',str(bedrock))
                # A supplied inventory record tests only the binding store, not native scanning.
                world = root/'Java Save'; world.mkdir()
                (world/'level.dat').write_bytes(b'opaque save fixture')
                record = {'name':'Java Save','path':str(world),'id':'fixture-id'}
                before = {str(p.relative_to(root)):p.read_bytes() for base in (projects,assets,world)
                          for p in base.rglob('*') if p.is_file()}
                state = workspace._remember_world_binding(projects/'STORY-One',record)
                self.assertEqual(state['bound_world'],record)
                self.assertIsNone(command('story','open','Two')['bound_world'])
                self.assertEqual(command('story','open','One')['bound_world'],record)
                reopened = CinterForgeCodeWorkspace(root,system='linux')
                self.assertEqual(reopened.operation({'operation':'story-state'})['bound_world'],record)
                after = {str(p.relative_to(root)):p.read_bytes() for base in (projects,assets,world)
                         for p in base.rglob('*') if p.is_file()}
                self.assertEqual(before,after)
                self.assertFalse((world/'CinterForge').exists())
        finally:
            if old_assets is None: os.environ.pop('CINTERFORGE_ASSETS_ROOT',None)
            else: os.environ['CINTERFORGE_ASSETS_ROOT']=old_assets

    def test_04e_story_folder_and_inform_discovery(self):
        """A folder is a project; only Build requires an Inform source."""
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        from runtime.CinterForgeState import _if_catalog
        builds = REPO.parent/'Builds'; builds.mkdir(exist_ok=True)
        old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
        try:
            with tempfile.TemporaryDirectory(prefix='TerminalSourceDiscovery-',dir=builds) as scratch:
                root=Path(scratch); projects=root/'InteractiveFiction/Projects'; assets=root/'Assets'
                projects.mkdir(parents=True); assets.mkdir(); (assets/'keep.txt').write_text('asset')
                self._example_assets(assets)
                empty=projects/'STORY-Empty'; empty.mkdir()
                zork=projects/'STORY-Zork-Example'; (zork/'Story').mkdir(parents=True)
                (zork/'Story/game.z3').write_bytes(b'\x03example'); (zork/'original.zil').write_text('ZIL')
                workspace=CinterForgeCodeWorkspace(root,system='linux')
                def command(*args): return workspace.operation({'operation':'application-command','args':list(args)})
                command('story','folders','projects',str(projects)); command('story','folders','assets',str(assets))
                self.assertFalse(command('story','open','Empty')['can_build'])
                self.assertFalse(workspace.operation({'operation':'story-state'})['can_publish'])
                with self.assertRaisesRegex(ValueError,'Build the Story'): command('story','publish','beta')
                self.assertFalse(command('story','open','Zork Example')['can_build'])
                self.assertIn('story-zork-example', _if_catalog(root))
                with self.assertRaisesRegex(ValueError,'Inform 7'): command('story','build')
                self.assertFalse(workspace.build_job)
                command('story','open','Empty')
                (empty/'nested').mkdir(); (empty/'nested/Adventure.NI').write_text('Inform')
                (empty/'nested/._ignored.ni').write_text('metadata')
                self.assertTrue(workspace.operation({'operation':'story-state'})['can_build'])
                self.assertEqual(workspace._inform_sources(empty),['nested/Adventure.NI'])
                (empty/'Other.ni').write_text('Inform')
                result=command('story','build')
                self.assertTrue(result['choose_source'])
                self.assertEqual(result['sources'],['Other.ni','nested/Adventure.NI'])
                with self.assertRaises(ValueError): command('story','build','../outside.ni')
                self.assertTrue(command('story','build','Other.ni')['not_implemented'])
                self.assertFalse(workspace.build_job)
                (empty/'Other.ni').unlink(); (empty/'nested/Adventure.NI').unlink()
                self.assertFalse(workspace.operation({'operation':'story-state'})['can_build'])
        finally:
            if old_assets is None: os.environ.pop('CINTERFORGE_ASSETS_ROOT',None)
            else: os.environ['CINTERFORGE_ASSETS_ROOT']=old_assets

    def test_04f_virtual_workspace_display_name(self):
        """Use actual workspace metadata without changing the mounted URI."""
        from host.codeoss.producer import _patch_cinterforge_workspace_name
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        from runtime.CinterForgeHTTPAuthorization import _code_workspace_name_script
        builds = REPO.parent / 'Builds'
        builds.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='TerminalWorkspaceName-', dir=builds) as scratch:
            root = Path(scratch)
            project = root / 'STORY-Name'
            project.mkdir()
            workspace = CinterForgeCodeWorkspace(root, system='linux')
            workspace.operation({'operation':'open-folder','path':str(project)})
            self.assertIn(b'_CINTERFORGE_WORKSPACE_NAME="STORY-Name"', _code_workspace_name_script(workspace))
            self.assertEqual(workspace._path('/'), project)
            other = root / 'Other Project'
            other.mkdir()
            workspace.operation({'operation':'open-folder','path':str(other)})
            self.assertIn(b'_CINTERFORGE_WORKSPACE_NAME="Other Project"', _code_workspace_name_script(workspace))
            self.assertEqual(workspace._path('/'), other)
            class EscapedName:
                def details(self):
                    return {'workspace_kind':'folder','folders':[{'name':'</script>é'}]}
            self.assertEqual(_code_workspace_name_script(EscapedName()).count(b'</script>'), 1)
            source = root / 'fork'
            target = source / 'src/vs/platform/workspace/common/workspace.ts'
            target.parent.mkdir(parents=True)
            target.write_text('export function toWorkspaceFolder(resource: URI): WorkspaceFolder {\n return new WorkspaceFolder({ uri: resource, index: 0, name: basenameOrAuthority(resource) });\n}\n')
            _patch_cinterforge_workspace_name(source)
            patched = target.read_text()
            self.assertIn("resource.scheme === 'cinterforge' && resource.path === '/'", patched)
            self.assertIn('_CINTERFORGE_WORKSPACE_NAME', patched)
            _patch_cinterforge_workspace_name(source)
            self.assertEqual(target.read_text(), patched)

    def test_04g_story_asset_roots_and_file_previews(self):
        """Real multi-root file operations, binary reads and Sponge projections."""
        import base64
        import gzip
        import html
        import struct
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        from runtime.CinterForgeHTTPAuthorization import _code_workspace_configuration
        from host.codeoss.extension_bundle import render_extension_bundle
        builds = REPO.parent/'Builds'; builds.mkdir(exist_ok=True)
        old_assets = os.environ.get('CINTERFORGE_ASSETS_ROOT')
        try:
            with tempfile.TemporaryDirectory(prefix='TerminalPreview-',dir=builds) as scratch:
                root=Path(scratch); projects=root/'Projects'; assets=root/'Assets'
                project=projects/'STORY-Test'; project.mkdir(parents=True); assets.mkdir()
                self._example_assets(assets)
                (project/'layout.json').write_text('{}')
                (assets/'layout.json').write_text('{"asset":true}')
                (assets/'.DS_Store').write_bytes(b'ignored')
                workspace=CinterForgeCodeWorkspace(root,system='linux')
                def command(*args): return workspace.operation({'operation':'application-command','args':list(args)})
                def op(operation,path,**extra): return workspace.operation({'operation':operation,'path':path,**extra})
                command('story','folders','projects',str(projects)); command('story','folders','assets',str(assets))
                command('story','open','Test')
                mount=workspace.ASSET_MOUNT; config=workspace.WORKSPACE_CONFIG
                self.assertEqual(workspace._path('/layout.json'),project/'layout.json')
                self.assertEqual(workspace._path(mount+'/layout.json'),assets/'layout.json')
                self.assertEqual([e['name'] for e in op('read-directory',mount)['entries']],['CraftMaster','layout.json'])
                settings=json.loads(base64.b64decode(op('read-file',config)['data']))
                self.assertEqual(settings['folders'],[{'uri':'cinterforge:/','name':'STORY-Test'},{'uri':'cinterforge:'+workspace.SDK_MOUNT,'name':'RuntimeSDK'},{'uri':'cinterforge:'+mount,'name':'Assets'}])
                source=('<meta id="vscode-workbench-web-configuration" data-settings="'+html.escape(json.dumps({'folderUri':{'scheme':'cinterforge','path':'/'}}),quote=True)+'">').encode()
                rendered=_code_workspace_configuration(source,workspace).decode()
                self.assertIn('workspaceUri',rendered); self.assertNotIn('folderUri',rendered)
                self.assertFalse((project/config[1:]).exists())
                with self.assertRaises((PermissionError,ValueError)): op('delete',mount,recursive=True)
                with self.assertRaises(PermissionError): op('delete',config)
                outside=root/'outside'; outside.write_text('private')
                try:
                    (assets/'outside').symlink_to(outside)
                except OSError: pass
                else:
                    with self.assertRaises(PermissionError): op('read-file',mount+'/outside')
                binary=b'0123456789'*(900_000)
                (assets/'sample.glb').write_bytes(binary)
                offset=0; chunks=[]
                while offset<len(binary):
                    response=op('preview-read',mount+'/sample.glb',offset=offset)
                    self.assertEqual(response['size'],len(binary)); chunks.append(base64.b64decode(response['data'])); offset=response['next']
                self.assertEqual(b''.join(chunks),binary)
                # Sponge v2 NBT: 2 x 2 x 1, air and three real block states.
                def string(value):
                    data=value.encode(); return struct.pack('>H',len(data))+data
                def tag(kind,name,data): return bytes([kind])+string(name)+data
                palette=b''.join(tag(3,name,struct.pack('>i',index)) for index,name in enumerate(('minecraft:air','minecraft:stone','minecraft:oak_planks')))+b'\0'
                raw=b'\x0a\0\0'+tag(3,'Version',struct.pack('>i',2))+b''.join(tag(2,name,struct.pack('>h',value)) for name,value in [('Width',2),('Height',2),('Length',1)])+tag(10,'Palette',palette)+tag(7,'BlockData',struct.pack('>i',4)+bytes([1,0,2,1]))+b'\0'
                (assets/'example.schem').write_bytes(gzip.compress(raw))
                model=op('schematic-preview',mount+'/example.schem')
                self.assertEqual(model['size'],[2,2,1]);self.assertEqual(model['min_y'],0)
                self.assertEqual(sorted(model['top']),[[0,0,2],[1,0,1]])
                self.assertEqual(sorted(model['front']),[[0,0,1],[0,1,2],[1,1,1]])
                self.assertEqual(sorted(model['right']),[[0,0,1],[0,1,1]])
                self.assertEqual(sorted(model['voxels']),[[0,0,0,1],[0,1,0,2],[1,1,0,1]])
                self.assertEqual(model['voxel_step'],1)
                self.assertEqual(workspace.operation({'operation':'layout-preview-geometry','paths':['Assets/example.schem']})['geometry']['Assets/example.schem']['size'],[2,2,1])
                # The real read-only preview capability serves HTML without
                # stripping scripts; styles, modules and WASM stay in its root.
                from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
                from urllib.request import urlopen, Request
                from urllib.error import HTTPError
                from urllib.parse import urlsplit
                import threading
                from runtime.CinterForgePreview import serve_preview
                from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
                play=project/'Play';play.mkdir()
                (play/'index.html').write_text('<!doctype html><html><head><link rel="stylesheet" href="style.css"></head><body><script>document.body.dataset.started="yes";</script></body></html>')
                (play/'style.css').write_text('body { color: red; }')
                (play/'engine.wasm').write_bytes(b'\x00asm\x01\x00\x00\x00')
                self.assertEqual(workspace.operation({'operation':'story-play-entry'})['path'],'/Play/index.html')
                game=project/'Game'; game.mkdir()
                (game/'index.html').write_text('<html>Game</html>')
                self.assertEqual(workspace.operation({'operation':'story-play-entry'})['path'],'/Game/index.html')
                (game/'index.html').unlink();game.rmdir()
                preview=op('html-preview-open','/Play/index.html')
                self.assertEqual(op('html-preview-open','/Play/index.html',session=preview['session']),preview)
                class PreviewHandler(CinterForgeHTTPAuthorization,BaseHTTPRequestHandler):
                    def do_GET(self):
                        if not serve_preview(self,urlsplit(self.path).path):self.send_error(404)
                    def log_message(self,*args):pass
                with ThreadingHTTPServer(('127.0.0.1',0),PreviewHandler) as server:
                    server.code_workspace=workspace
                    worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
                    try:
                        base='http://127.0.0.1:'+str(server.server_port)+preview['url'].rsplit('/',1)[0]+'/'
                        with urlopen(base+'index.html',timeout=5) as response:
                            page=response.read().decode();self.assertIn('document.body.dataset.started',page)
                            self.assertIn('cinterforge-preview-location',page)
                            self.assertIn('href="style.css"',page)
                            policy=response.headers['Content-Security-Policy']
                            self.assertIn('wasm-unsafe-eval',policy);self.assertIn('allow-scripts',policy)
                            self.assertNotIn('allow-same-origin',policy)
                        with urlopen(Request(base+'style.css',headers={'Origin':'null'}),timeout=5) as response:
                            self.assertEqual(response.read(),(play/'style.css').read_bytes())
                        with urlopen(base+'engine.wasm',timeout=5) as response:
                            self.assertEqual(response.headers['Content-Type'],'application/wasm')
                        for path,headers in [('%2e%2e/layout.json',{}),('style.css',{'Origin':'https://foreign.example'})]:
                            with self.assertRaises(HTTPError) as caught:urlopen(Request(base+path,headers=headers),timeout=5)
                            self.assertEqual(caught.exception.code,404)
                        workspace.operation({'operation':'html-preview-close','session':preview['session']})
                        with self.assertRaises(HTTPError):urlopen(base+'index.html',timeout=5)
                    finally:server.shutdown();worker.join(timeout=5)
                bundle=render_extension_bundle(REPO/'webapp/codeoss/extension')
                self.assertIn('cinterforge.layoutPreview.open',bundle)
                self.assertIn('markdown.api.render',bundle)
                self.assertIn('message.bindings=result.bindings',bundle)
                self.assertIn('markdown-preview-link',bundle)
                self.assertIn('vscode.markdown-language-features',bundle)
                self.assertIn("json:'application/json'",bundle)
                self.assertIn("docx:'application/vnd.openxmlformats-officedocument.wordprocessingml.document'",bundle)
                self.assertIn('story-play-entry',bundle)
                self.assertIn('inform7-preview',bundle)
                self.assertIn('inform7-preview-open',bundle)
                self.assertIn('rive-preview-open', bundle)
                self.assertIn('rive-preview-reply', bundle)
                self.assertIn('rive-preview-reset', bundle)
                self.assertIn('cinterforge.previewFile.close', bundle)
                extension=REPO/'webapp/codeoss/extension'
                manifest=json.loads((extension/'package.json').read_text('utf-8'))
                language=next(row for row in manifest['contributes']['languages'] if row['id']=='rivescript')
                grammar=next(row for row in manifest['contributes']['grammars'] if row['language']=='rivescript')
                self.assertEqual(language['extensions'], ['.rive'])
                self.assertEqual(json.loads((extension/grammar['path']).read_text())['scopeName'], 'source.rivescript')
                self.assertTrue((extension/language['configuration']).is_file())
                for operation in ('rive-preview-open','rive-preview-reply','rive-preview-close'):
                    with self.assertRaises(ValueError): op(operation, '/layout.json', text='! version = 2.0')
                    with self.assertRaises(ValueError): op(operation, '/../private.rive', text='! version = 2.0')
                (project/'dialogue.rive').write_text('! version = 2.0')
                with self.assertRaises(ValueError): op('rive-preview-open', '/dialogue.rive', text=None)
                with self.assertRaises(ValueError): op('rive-preview-reply', '/dialogue.rive', session='unknown', message='hello')
                self.assertIn('cinterforge.previewFile.load',bundle)
                from host.codeoss.producer import CINTERFORGE_PROVIDER_SOURCE, CINTERFORGE_LAYOUT_PREVIEW_SOURCE, _patch_cinterforge_bootstrap_provider
                self.assertIn("this.rawRequest('preview-read', resource, { offset })",CINTERFORGE_PROVIDER_SOURCE)
                self.assertIn('resolver.registerEditor',CINTERFORGE_LAYOUT_PREVIEW_SOURCE)
                self.assertIn("'glb', 'schem'",CINTERFORGE_LAYOUT_PREVIEW_SOURCE)
                # An existing acquired Code-OSS tree must also receive the new reader.
                source=root/'CodeOSS'; main=source/'src/vs/workbench/browser/web.main.ts'
                main.parent.mkdir(parents=True)
                from host.codeoss.producer import CINTERFORGE_STATIC_FILE_PROVIDER_SOURCE
                old_provider=CINTERFORGE_PROVIDER_SOURCE.replace("this.rawRequest('preview-read', resource, { offset })","this.rawRequest('old-read', resource, { offset })")
                main.write_text('before\n'+old_provider+CINTERFORGE_STATIC_FILE_PROVIDER_SOURCE+'after\n')
                _patch_cinterforge_bootstrap_provider(source)
                self.assertEqual(main.read_text(),'before\n'+CINTERFORGE_PROVIDER_SOURCE+CINTERFORGE_STATIC_FILE_PROVIDER_SOURCE+'after\n')
                _patch_cinterforge_bootstrap_provider(source)
                self.assertEqual(main.read_text(),'before\n'+CINTERFORGE_PROVIDER_SOURCE+CINTERFORGE_STATIC_FILE_PROVIDER_SOURCE+'after\n')
                # Code uses its own static resource origin and the same verified Terminal pins.
                ui=(REPO/'webapp/codeoss/extension/workbench_ui.js').read_text()
                self.assertIn('vendor/babylon/babylon.js',ui)
                self.assertIn('vendor/babylon/babylonjs.loaders.min.js',ui)
                self.assertNotIn('/assets-library/vendor/babylon',ui)
                self.assertIn('Elevation · XY',ui)
                self.assertIn('previewMarkdown(message,body,session)',ui)
                self.assertIn('cf-binding-table',ui)
                # Exercise the actual Story JSON dispatcher before generic preview loading.
                node = shutil.which('node') or str(REPO.parent / 'Builds/Toolchains/mac/env/bin/node')
                self.assertTrue(Path(node).is_file(), 'Node required for Story preview routing Test')
                story_router = (extension/'editor/StoryWorkspace.js').read_text('utf-8')
                coordinator = (extension/'extension.js').read_text('utf-8')
                route = coordinator.index('await CinterForgeCode.openStoryJSONPreview(uri,openStorySite,openStoryPath,focus,activeGroup)')
                self.assertLess(route, coordinator.index('return await loadFilePreview(uri)', route))
                self.assertIn("const openPreview = async (resource, focus = true, activeGroup = false)", coordinator)
                self.assertIn("const key=vscode.Uri.from({scheme:'cinterforge',path:spec.sourcePath}).toString()", coordinator)
                self.assertIn("layoutPanels.delete(key);", coordinator)
                self.assertIn("for(const current of filePreviews.values())if(current.storySite)", coordinator)
                self.assertIn("destination.pathname==='/server-log/'", (REPO/'webapp/client/asset/CinterForgeAssetTabs.js').read_text('utf-8'))
                setup = r'''

const assert=require('node:assert/strict');
const state={current:{files:{world:'/Source/world.json',people:'/Source/people.json',places:'/Source/places.json',things:'/Source/things.json',layout:'/Source/layout.json',walkthrough:'/Source/walkthrough.json',validation:'/Source/validation.json'},groups:{people:[{id:'cinter',name:'Cinter',source:'/Source/People/cinter/entity.json'}]}},sources:['/Source/Lobby.inform/Source/story.ni']};
let calls=[],requests=0,choose;
globalThis.CinterForgeCode={vscode:{window:{showQuickPick:async()=>choose}},request:async(path,body)=>{assert.equal(path,'/code/command');assert.equal(body.operation,'story-workspace');requests++;return state;}};
'''
                checks = r'''

(async()=>{
 const openSite=async(...args)=>calls.push(['site',...args]);
 const openPath=async(...args)=>calls.push(['path',...args]);
 const route=(path,scheme='cinterforge')=>CinterForgeCode.openStoryJSONPreview({path,scheme},openSite,openPath,false,false);
 for(const [name,group] of [['world','home'],['people','people'],['places','places'],['things','things']]){
   assert.equal(await route('/Source/'+name+'.json'),true);
   const [kind,spec,focus,active]=calls.pop();assert.equal(kind,'site');assert.equal(spec.group,group);assert.equal(spec.entity,null);assert.equal(spec.sourcePath,'/Source/'+name+'.json');assert.equal(focus,false);assert.equal(active,false);
 }
 for(const kind of ['walkthrough','validation']){assert.equal(await route('/Source/'+kind+'.json'),true);const [type,spec]=calls.pop();assert.equal(type,'path');assert.equal(spec.kind,kind);assert.equal(spec.layoutPath,'/Source/layout.json');assert.equal(spec.source,'Source/Lobby.inform/Source/story.ni');}
 assert.equal(await route('/Source/People/cinter/entity.json'),true);assert.equal(calls.pop()[1].entity,'cinter');
 const before=requests;
 for(const path of ['/Source/website.json','/Source/layout.json','/Assets/people.json','/Game/Story/people.json','/Source/People/cinter/custom.json'])assert.equal(await route(path),false);
 assert.equal(await route('/Source/people.json','file'),false);assert.equal(requests,before);
 state.current.files.people='/Data/characters.json';assert.equal(await route('/Data/characters.json'),true);assert.equal(calls.pop()[1].group,'people');
 state.sources.push('/Source/Other.inform/Source/story.ni');assert.equal(await route('/Source/world.json'),true);assert.equal(calls.length,0);
 choose=state.sources[1];assert.equal(await route('/Source/world.json'),true);assert.equal(calls.pop()[1].source,choose.slice(1));
 delete state.current.files.layout;await assert.rejects(route('/Source/walkthrough.json'),/layout.json/);
 CinterForgeCode.request=async()=>{throw Error('actual backend error');};await assert.rejects(route('/Source/world.json'),/actual backend error/);
 console.log('Story JSON preview routing PASS');
})().catch(error=>{console.error(error);process.exitCode=1;});
'''
                result = subprocess.run([node, '-e', setup + story_router + checks], text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
                # Exercise the production parent transport itself, including a
                # response beyond the ordinary 12-second bridge deadline.
                transport = (extension/'runtime/ControlTransport.js').read_text('utf-8')
                transport_setup = r"""
const assert=require('node:assert/strict');
let deadlines=[], timers=new Map(), serial=0, pending;
globalThis.CinterForgeCode={vscode:{}};
globalThis.location={protocol:'file:',origin:'null'};
globalThis.setTimeout=(fn,ms)=>{const id=++serial;deadlines.push(ms);timers.set(id,fn);return id;};
globalThis.clearTimeout=id=>timers.delete(id);
globalThis.BroadcastChannel=class {
  close(){}
  postMessage(msg){
    if(msg.type==='host-probe')this.onmessage({data:{type:'host-probe-response',requestId:msg.requestId,ok:true,payload:{kind:'terminal'}}});
    else pending=()=>this.onmessage({data:{type:'host-request-response',requestId:msg.requestId,ok:msg.body.operation!=='story-path-preview',payload:{ready:true},error:'actual path worker error'}});
  }
};
"""
                transport_checks = r"""
(async()=>{
 const C=globalThis.CinterForgeCode;await C.detectTerminalHost();
 for(const operation of ['story-workspace','story-website-preview','story-path-preview','stat','inform7-preview','rive-preview-open']){
   const work=C.request('/code/command',{operation});
   assert.equal(deadlines.at(-1),operation.startsWith('story-')?120000:operation==='inform7-preview'?60000:operation==='rive-preview-open'?90000:12000);
   pending();if(operation==='story-path-preview')await assert.rejects(work,/actual path worker error/);else assert.deepEqual(await work,{ready:true});
 }
 assert.equal(timers.size,0);console.log('Story preview transport PASS');
})().catch(error=>{console.error(error);process.exitCode=1;});
"""
                result = subprocess.run([node, '-e', transport_setup + transport + transport_checks], text=True, capture_output=True)
                self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        finally:
            if old_assets is None: os.environ.pop('CINTERFORGE_ASSETS_ROOT',None)
            else: os.environ['CINTERFORGE_ASSETS_ROOT']=old_assets

    def test_04h_code_zoomify_preview_ranges(self):
        """Exercise the real Code map HTTP reader with a packed and loose pyramid."""
        from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
        from urllib.request import urlopen, Request
        from urllib.error import HTTPError
        from urllib.parse import quote, urlsplit
        import threading
        import struct
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
        from runtime.CinterForgeCraftMasterMap import code_zoomify_file, serve_code_zoomify
        builds = REPO.parent/'Builds'; builds.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='ZoomifyPreview-',dir=builds) as scratch:
            root=Path(scratch); project=root/'Project'; project.mkdir()
            workspace=CinterForgeCodeWorkspace(root,system='linux')
            workspace._select(str(project),'folder')
            png=bytes.fromhex('89504e470d0a1a0a0000000d49484452000000010000000108060000001f15c4890000000b49444154789c636000020000050001a5f645400000000049454e44ae426082')
            header=bytearray(1064)
            for offset,value in ((4,106),(108,512),(116,4),(124,1),(1052,1),(1056,1)):
                struct.pack_into('>I',header,offset,value)
            packed=bytes(header)+struct.pack('>Q',1072+len(png))+png
            (project/'World #1.pff').write_bytes(packed)
            live=project/'World Zoomify'; group=live/'TileGroup0'; group.mkdir(parents=True)
            xml=b'<IMAGE_PROPERTIES WIDTH="1" HEIGHT="1" NUMTILES="1" TILESIZE="512" />'
            (live/'ImageProperties.xml').write_bytes(xml); (group/'0-0-0.png').write_bytes(png)
            self.assertEqual(code_zoomify_file(workspace,'/World #1.pff'),(project/'World #1.pff','pff'))
            self.assertEqual(code_zoomify_file(workspace,'/World Zoomify/ImageProperties.xml'),(live,'zfy'))
            class Handler(CinterForgeHTTPAuthorization, BaseHTTPRequestHandler):
                def do_GET(self):
                    if not serve_code_zoomify(self,urlsplit(self.path).path):self.send_error(404)
                def log_message(self,*args):pass
            with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
                server.code_workspace=workspace
                worker=threading.Thread(target=server.serve_forever,daemon=True);worker.start()
                try:
                    base='http://127.0.0.1:'+str(server.server_port)+'/code/zoomify/'
                    pff=base+'pff/'+quote('/World #1.pff',safe='')
                    zfy=base+'zfy/'+quote('/World Zoomify',safe='')
                    with urlopen(Request(pff,headers={'Range':'bytes=0-1063'}),timeout=5) as r:
                        self.assertEqual(r.status,206);self.assertEqual(r.read(),header)
                        self.assertEqual(r.headers['Content-Range'],f'bytes 0-1063/{len(packed)}')
                    with urlopen(Request(pff,headers={'Range':f'bytes=1072-{len(packed)-1}'}),timeout=5) as r:
                        self.assertEqual(r.read(),png)
                    with urlopen(zfy+'/ImageProperties.xml',timeout=5) as r:self.assertEqual(r.read(),xml)
                    with urlopen(zfy+'/TileGroup0/0-0-0.png',timeout=5) as r:self.assertEqual(r.read(),png)
                    with urlopen(base+'index.html?path='+quote('/World Zoomify/ImageProperties.xml'),timeout=5) as r:
                        body=r.read().decode();self.assertIn('data-zfy=',body);self.assertIn('renderer.js',body)
                        self.assertIn("img-src 'self' blob:",r.headers['Content-Security-Policy'])
                    for url,headers,status in [(pff,{'Range':'bytes=0-999999'},416),
                            (zfy+'/../private.txt',{},404), (pff,{'Origin':'https://foreign.example'},403)]:
                        with self.assertRaises(HTTPError) as caught:urlopen(Request(url,headers=headers),timeout=5)
                        self.assertEqual(caught.exception.code,status)
                finally:server.shutdown();worker.join(timeout=5)

    def test_04i_code_spreadsheet_formats(self):
        """Check the actual editor serializer and format bindings, without fetching packages in Test."""
        from host.codeoss.producer import SPREADSHEET_PACKAGES, CINTERFORGE_LAYOUT_PREVIEW_SOURCE
        from host.codeoss.extension_bundle import render_extension_bundle
        ui = (REPO / 'webapp/codeoss/extension/workbench_ui.js').read_text()
        for name, version, files in SPREADSHEET_PACKAGES:
            for rel in files:
                self.assertIn(name + '/' + rel, ui)
        self.assertIn("'csv', 'tsv', 'tab'", CINTERFORGE_LAYOUT_PREVIEW_SOURCE)
        bundle = render_extension_bundle(REPO / 'webapp/codeoss/extension')
        self.assertIn('spreadsheet-save', bundle)
        self.assertIn('vscode.workspace.fs.writeFile(current.uri,bytes)', bundle)
        self.assertIn('before!==message.base', bundle)
        self.assertIn('cinterforge.layoutPreview.saved', CINTERFORGE_LAYOUT_PREVIEW_SOURCE)
        # Exercise the real pure serializer with the Node already used by Code.
        node = shutil.which('node')
        if not node:
            node = str(REPO.parent / 'Builds/Toolchains/mac/env/bin/node')
        self.assertTrue(node and Path(node).is_file(), 'Node required for spreadsheet serialization Test')
        source = ui[ui.index('    function parseDelimited('):ui.index('    function spreadsheetSave(')]
        cases = r'''
const assert=require('node:assert/strict');
const text='Name,ID,Note\r\n"a,b",001,"two\nlines"\r\n"say ""hi""",=A1,\r\n';
const csv=spreadsheetDocument(text,'text/csv');
assert.deepEqual(csv.rows,[['Name','ID','Note'],['a,b','001','two\nlines'],['say "hi"','=A1','']]);
assert.equal(csv.encode(csv.rows),text);
csv.rows[1][1]='0007';assert.equal(parseDelimited(csv.encode(csv.rows),',').rows[1][1],'0007');
const tsv=spreadsheetDocument('a\tb\n"x\ty"\t007','text/tab-separated-values');
assert.deepEqual(tsv.rows,[['a','b'],['x\ty','007']]);assert.equal(tsv.encode(tsv.rows),'a\tb\n"x\ty"\t007');
const json=spreadsheetDocument('[{"name":"007","n":12,"on":true,"missing":null}]','application/x-cinterforge-json-table');
json.rows[0][1]='13';assert.deepEqual(JSON.parse(json.encode(json.rows)),[{name:'007',n:13,on:true,missing:null}]);
assert.throws(()=>spreadsheetDocument('{"places":{}}','application/x-cinterforge-json-table'));
assert.throws(()=>spreadsheetDocument('[[9007199254740993]]','application/x-cinterforge-json-table'));
assert.throws(()=>parseDelimited('"unfinished',','));
assert.deepEqual([...Buffer.from(spreadsheetBase64('abc',true),'base64')],[239,187,191,97,98,99]);
'''
        result = subprocess.run([node, '-e', source + '\n' + cases], text=True, capture_output=True)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)

    def test_04j_code_preview_package_integrity(self):
        """Real staging cleanup must preserve byte-verified preview payloads."""
        from host.codeoss.producer import (DOCUMENT_PREVIEW_PACKAGES,
            _prune_static_web_runtime, _strip_dangling_source_map_references,
            _spreadsheet_package_ready)
        builds = REPO.parent / 'Builds'
        builds.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='preview-package-integrity-', dir=builds) as scratch:
            web = Path(scratch)
            vendor = web / 'extensions/cinterforge-if/vendor'
            packages = []
            # Small local file fixtures exercise the production receipt validator
            # and cleanup; these are not substitutes for the real staged libraries.
            for name, version, required in DOCUMENT_PREVIEW_PACKAGES:
                root = vendor / name
                root.mkdir(parents=True)
                payloads = {'LICENSE': b'fixture license\n'}
                for rel in required:
                    payloads[rel] = (b'body {}\n/*# sourceMappingURL=absent.css.map */\n'
                                     if rel.endswith('.css') else
                                     b'globalThis.preview = true;\n//# sourceMappingURL=absent.js.map\n')
                payloads['retained.js.map'] = b'{"version":3}'
                for rel, data in payloads.items():
                    path = root / rel
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                (root / 'receipt.json').write_text(json.dumps({
                    'name': name, 'version': version,
                    'files': {rel: hashlib.sha256(data).hexdigest()
                              for rel, data in payloads.items()}
                }))
                self.assertTrue(_spreadsheet_package_ready(root, name, version, required))
                packages.append((root, name, version, required, payloads))
            upstream = web / 'out'
            upstream.mkdir()
            script = upstream / 'workbench.js'
            script.write_bytes(b'globalThis.code = true;\n//# sourceMappingURL=workbench.js.map\n')
            mapping = upstream / 'workbench.js.map'
            mapping.write_bytes(b'{}')
            self.assertEqual(_prune_static_web_runtime(web)['maps'], 1)
            self.assertEqual(_strip_dangling_source_map_references(web), 1)
            self.assertFalse(mapping.exists())
            self.assertNotIn('sourceMappingURL', script.read_text())
            for root, name, version, required, payloads in packages:
                self.assertTrue(_spreadsheet_package_ready(root, name, version, required), name)
                for rel, data in payloads.items():
                    self.assertEqual((root / rel).read_bytes(), data, rel)
                # A real alteration must still invalidate the receipt.
                (root / required[0]).write_bytes(b'tampered')
                self.assertFalse(_spreadsheet_package_ready(root, name, version, required), name)

    def test_04k_packaged_documentation_workspace(self):
        """Stage the actual authored guides and exercise the read-only workspace mount and replacement PDF."""
        import base64
        import re
        from urllib.parse import unquote
        from host.python.manager import stage_code_documentation
        from host.lifecycle.universal_package import _files_under
        from host.lifecycle.documentation import built_pdf
        from runtime.CinterForgeCode import CinterForgeCodeWorkspace
        builds = REPO.parent / 'Builds'
        pdf = built_pdf(builds)
        self.assertTrue(pdf.is_file(), 'Documentation PDF missing; run Build')
        self.assertTrue(pdf.read_bytes().startswith(b'%PDF-'))
        builds.mkdir(exist_ok=True)
        source = REPO / 'docs/Documentation'
        with tempfile.TemporaryDirectory(prefix='Documentation-', dir=builds) as scratch:
            root = Path(scratch)
            stage_code_documentation(REPO, root / 'webapp')
            staged = root / 'webapp/data/Documentation'
            expected = _files_under(source, 'Documentation')
            actual = _files_under(staged, 'Documentation')
            self.assertEqual(set(expected), set(actual))
            for name, path in expected.items():
                self.assertEqual(path.read_bytes(), actual[name].read_bytes(), name)
            for doc in staged.rglob('*.md'):
                for target in re.findall(r'\]\(([^)\s]+)\)', doc.read_text('utf-8')):
                    target = unquote(target.split('#', 1)[0])
                    if target and not re.match(r'^[a-zA-Z][a-zA-Z0-9+.-]*:', target):
                        self.assertTrue((doc.parent / target).is_file(), f'{doc.name}: {target}')
            project = root / 'STORY-Example'
            project.mkdir()
            for platform in ('mac', 'linux', 'win'):
                workspace = CinterForgeCodeWorkspace(root / platform, system=platform, documentation=staged, documentation_pdf=pdf)
                workspace._publish_documentation_pdf(project)
                self.assertEqual((project / workspace.DOCUMENTATION_PDF).read_bytes(), pdf.read_bytes())
                workspace.operation({'operation':'open-folder','path':str(project)})
                details = workspace.details()
                mount = details['documentation_mount']
                guide = details['user_guide']
                self.assertTrue(guide.endswith('/01 - User Manual.md'))
                config = workspace.operation({'operation':'read-file','path':details['workspace_config']})
                self.assertIn({'uri':'cinterforge:' + mount,'name':'Documentation'},
                              json.loads(base64.b64decode(config['data']))['folders'])
                contents = workspace.operation({'operation':'read-file','path':guide})
                self.assertEqual(base64.b64decode(contents['data']), (staged / workspace.USER_GUIDE).read_bytes())
                with self.assertRaises(PermissionError):
                    workspace.operation({'operation':'write-file','path':guide,'data':'dGVzdA=='})
                with self.assertRaises(PermissionError):
                    workspace.operation({'operation':'write-file','path':mount + '/Notes.md','data':'dGVzdA==','create':True})
                with self.assertRaises(ValueError):
                    workspace.operation({'operation':'delete','path':mount,'recursive':True})
                self.assertEqual(workspace.documentation, staged.resolve())
                target = project / workspace.DOCUMENTATION_PDF
                target.write_bytes(b'previous PDF')
                workspace._publish_documentation_pdf(project)
                self.assertEqual(target.read_bytes(), pdf.read_bytes())
                self.assertEqual(list(project.glob('*.pdf')), [target])
                self.assertEqual(list(project.glob('DocumentationPDF-*')), [])
                self.assertFalse(list((root / platform).rglob('Documentation-*')))

    def test_04_game_catalogs_and_hidden_easter_egg(self):
        """Preserve authored game/IF/Classic Mac catalogs and hidden Lagomorph."""
        import re
        games = json.loads((REPO / 'webapp/data/mac_games.json').read_text())
        titles = json.loads((REPO.parent / 'Builds/CinterForgeServer/ServerSDK/Stage/ServerSDK/Common/InteractiveFiction/if_titles.json').read_text())
        self.assertEqual(len(games['games']), 61)
        self.assertEqual(len(titles['titles']), 16)
        self.assertEqual(len({item['command'] for item in games['games']}), 61)
        terminal = (REPO / 'webapp/runtime/CinterForgeCommands.py').read_text() + (REPO / 'webapp/runtime/CinterForgeState.py').read_text()
        self.assertIn('lagomorph', terminal.lower())
        self.assertTrue((REPO / 'webapp/index.html').is_file())
        self.assertIn('codeoss', (REPO / 'webapp/data/terminal_styles.json').read_text().lower())

    def test_04l_permanent_terminal_command_groups(self):
        """Keep the startup command directory stable without expanding grants."""
        sys.path.insert(0, str(REPO / 'webapp'))
        from runtime.CinterForgeCommands import _visible_help
        expected = [
            ['games', 'play'],
            ['craftmaster', 'worlds', 'discord', 'java', 'bedrock', 'services', 'deploy'],
            ['code', 'debugger', 'build', 'assets', 'stories', 'system'],
        ]
        for configured in (False, True):
            for installed in (False, True):
                for grants in ({}, {'assets': True, 'discord': True}):
                    with self.subTest(configured=configured, installed=installed, grants=grants):
                        text = _visible_help(grants, devtools_installed=installed,
                                             cfdev_config=configured)
                        sections = text.removeprefix('Commands:\n').strip().split('\n\n')
                        self.assertEqual([[line.split()[0] for line in group.splitlines()]
                                          for group in sections], expected)
                        self.assertEqual('DevTools required' in text, not installed)
                        self.assertEqual('(not configured)' in text, not (configured and grants))

    def test_04l_stage_reconciles_retired_owned_files(self):
        """Exercise the actual incremental Stage and cache-hit paths in an isolated file fixture."""
        from host.lifecycle import universal_package as up, unpacked_release as ur
        workspace_builds = REPO.parent / 'Builds'
        workspace_builds.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='StageReconcile-', dir=workspace_builds) as tmp:
            fixture = Path(tmp)
            builds, steam = fixture / 'Builds', fixture / 'steamapps'
            builds.mkdir()
            steam.mkdir()
            target, release = 'linux', up.HOST_RELEASE
            prefix = up.terminal_webapp_prefix(target, release)
            root = up._steam_release_path(steam, target, release)
            source = builds / 'fixture-resource'
            source.write_bytes(b'authored fixture resource')
            def entry():
                return {'source': str(source), 'sha256': ur._sha(source),
                        'bytes': source.stat().st_size, 'mode': 0o644, 'stat': ur._stat(source)}
            files = {prefix + name: entry() for name in up._terminal_resource_members()}
            old_name = prefix + 'retired-owned.js'
            files[old_name] = entry()
            def write_build():
                fingerprint = ur._fingerprint({k: [v['sha256'], v['mode']] for k, v in files.items()})
                ur._atomic_json(ur._built_receipt(builds, release), {
                    'schema': ur.BUILT_SCHEMA, 'release': release,
                    'targets': {target: {'files': files, 'fingerprint': fingerprint,
                                         'bytes': sum(v['bytes'] for v in files.values())}}})
            def stage():
                ur.stage_four(builds, release=release, steamapps=steam, targets=(target,))
            write_build()
            stage()
            # An old installed report is not in the current Build, even if
            # the Stage receipt matches and all inventoried bytes are unchanged.
            for name in up.RETIRED_TERMINAL_WEBAPP:
                path = root / (prefix + name)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b'old report')
            unrelated = root / (prefix + 'unmanaged-user-file.txt')
            unrelated.write_bytes(b'keep')
            receipt_path = root / 'stage-receipt.json'
            receipt = json.loads(receipt_path.read_text())
            receipt.pop('managed_files')
            ur._atomic_json(receipt_path, receipt)  # legacy receipt migration
            self.assertFalse(ur.status_four(builds, steamapps=steam, targets=(target,))['targets'][target]['steam_receipt_matches'])
            stage()
            for name in up.RETIRED_TERMINAL_WEBAPP:
                self.assertFalse((root / (prefix + name)).exists())
            self.assertEqual(json.loads(receipt_path.read_text())['managed_files'], sorted(files))
            del files[old_name]
            write_build()
            stage()
            self.assertFalse((root / old_name).exists())
            self.assertEqual(unrelated.read_bytes(), b'keep')
            self.assertTrue(ur.status_four(builds, steamapps=steam, targets=(target,))['targets'][target]['steam_receipt_matches'])
            before = receipt_path.stat().st_mtime_ns
            stage()
            self.assertEqual(receipt_path.stat().st_mtime_ns, before)
            # A malicious retired-path symlink must not delete an external file.
            external = fixture / 'external.txt'
            external.write_bytes(b'outside')
            retired = root / (prefix + up.RETIRED_TERMINAL_WEBAPP[0])
            retired.symlink_to(external)
            with self.assertRaisesRegex(RuntimeError, 'Unsafe retired Stage file symlink'):
                stage()
            self.assertEqual(external.read_bytes(), b'outside')

    def test_05_test_phase_is_not_invoked_by_setup(self):
        """Assert the actual CLI's Setup branch doesn't call Test by mistake."""
        source = (REPO / 'Cinter').read_text()
        setup_start = source.index("if argv in (['setup', 'all']")
        setup_end = source.index('    # Three unpacked native Build outputs', setup_start)
        body = source[setup_start:setup_end]
        self.assertNotIn("'host/linux/lifecycle.py'), 'test'", body)
        self.assertNotIn("'host.guest_runtime_acceptance'", body)
        self.assertNotIn("'host/lifecycle/test.py'", body)
        self.assertNotIn("'test', selected", body)
        self.assertIn('managed_amd64_backend', body)
        self.assertIn('prepare_server_test_fixture(BUILDS)', body)
        self.assertNotIn("craftmaster_world_command(BUILDS, ['setup', 'worlds'", body)

    def test_06_build_and_stage_do_not_call_smoke_suite(self):
        """The only root-suite launcher is the explicit Test dispatcher."""
        source = (REPO / 'Cinter').read_text()
        self.assertEqual(source.count('_run_automated_regression_tests()'), 2)
        self.assertIn("'stage', selected", source)
        self.assertIn("'test', selected", source)
        self.assertIn("'-B', '-m', 'host.lifecycle.test', '-q'", source)
        import inspect
        smoke = inspect.getsource(run_staged_java_smoke)
        self.assertIn("'serve',*common,'--check'", smoke)
        self.assertNotIn("'generate'", smoke)
        self.assertNotIn("'convert'", smoke)
        self.assertNotIn('--verify-generated-spawn', smoke)
        self.assertNotIn('validated_worlds(', smoke)


class RealStagedSystemSmoke(unittest.TestCase):
    """High-value Mac release checks after completed Setup + Build + Stage."""

    @classmethod
    def setUpClass(cls):
        if platform.system() != 'Darwin':
            raise RuntimeError('Real staged Mac release smoke requires macOS (no mocks)')
        cls.builds = REPO.parent / 'Builds'
        if not cls.builds.is_dir() or cls.builds.is_symlink():
            raise RuntimeError('Real smoke requires sibling Builds from Setup')
        from host.lifecycle.universal_package import HOST_RELEASE
        from host.lifecycle.unpacked_release import _load
        cls.release = HOST_RELEASE
        cls.receipt = _load(cls.builds, cls.release)
        cls.full_release = os.environ.get('CINTER_TEST_FULL_RELEASE') == '1'
        if 'mac' not in cls.receipt['targets']:
            raise RuntimeError('Mac smoke requires Mac Build receipt; run Build + Stage')

    def test_07_real_build_inputs_and_all_staged_artifacts(self):
        """Check source hashes, Build sizes and matching Steam Stage receipts."""
        from host.lifecycle.unpacked_release import status_four
        from host.lifecycle.universal_package import FOUR_TARGETS
        self.assertLessEqual(set(self.receipt['targets']), set(FOUR_TARGETS))
        status = status_four(self.builds, targets=('mac',))
        for target, report in self.receipt['targets'].items():
            if target != 'mac':
                continue  # Other platforms have their own explicit Test phases.
            with self.subTest(target=target):
                self.assertEqual(report['file_count'], len(report['files']))
                self.assertGreater(report['bytes'], 0)
                stage = status['targets'][target]
                self.assertTrue(stage['build_present'], f'{target} Build receipt missing')
                self.assertTrue(stage['steam_receipt_matches'],
                                f'{target} Stage receipt/files mismatch at {stage["steam_root"]}: '
                                f'{stage.get("steam_receipt_error", "no diagnostic")}')
                self.assertTrue(stage['steam_app_root_present'],
                                f'{target} staged app directory missing at '
                                f'{stage["steam_root"]}: '
                                f'{stage.get("steam_receipt_error", "no diagnostic")}')
                # Stage has already verified all Build bytes; sample concrete
                # published inputs instead of re-reading a 7 GiB SDK twice.
                names = sorted(report['files'])
                for name in {names[0], names[len(names)//2], names[-1]}:
                    item = report['files'][name]
                    source = Path(item['source'])
                    self.assertTrue(source.is_file() and not source.is_symlink())
                    self.assertTrue(source.resolve().is_relative_to(self.builds.resolve()))
                    self.assertEqual(_sha256(source), item['sha256'])
                if target in ('mac', 'linux', 'win'):
                    # Real platform-matched CraftMaster bytes are mandatory in
                    # every installed Terminal, independent of its DevTools.
                    from host.lifecycle.universal_package import APP_ROOTS
                    from host.lifecycle.craftmaster_dependency import verify_embedded_craftmaster
                    app = Path(stage['steam_root']) / APP_ROOTS[target]
                    if target in ('win', 'linux'):
                        verify_staged_zeroconf_library(app, target, self.release)
                    binary = verify_embedded_craftmaster(app, target)
                    self.assertGreater(binary.stat().st_size, 1024)
                    # `Cinter test mac` must not reject a previous Linux/
                    # Windows Stage merely because only Mac was rebuilt.
                    # Their source-integrity checks run in `Cinter test linux`
                    # and `Cinter test win`, including during `test all`.
                    if target == 'mac':
                        from host.lifecycle.webapp_dependency import verify_workspace_site
                        verify_workspace_site(self.builds, app / 'Contents/Resources/Builds')
                        verify_staged_asset_modules(app, target, self.release)
                        run_staged_java_smoke(self.builds, app, target, self.release)

    def test_08_real_signed_mac_app_and_codeoss_lagomorph(self):
        """Verify the exact signed staged native app and real bundled assets."""
        from host.mac.mac_app import test as inspect_staged_app, accept_native_ui
        from host.lifecycle.unpacked_release import status_four
        from host.lifecycle.universal_package import APP_ROOTS
        inspect_staged_app(self.builds)
        stage = status_four(self.builds, targets=('mac',))
        location = stage['targets']['mac']
        self.assertTrue(location['steam_receipt_matches'],
                        'Cannot launch an unverified Steam Stage Mac application')
        steam = Path(stage['steam_destination']).parents[2]
        release_dir = Path(location['steam_root'])
        app = release_dir / APP_ROOTS['mac']
        embedded = app / 'Contents/Resources/Builds'
        # These assets are needed by the actual installed HTTP/Code-OSS server,
        # not merely by a producer workbench in sibling Builds.
        code = embedded / 'CodeOSS/extensions'
        extension = REPO/'webapp/codeoss/extension'
        installed_extension = code/'cinterforge-if'
        for member in ('syntaxes/rivescript.tmLanguage.json', 'rivescript-language-configuration.json', 'workbench_ui.js'):
            self.assertEqual(_sha256(installed_extension/member), _sha256(extension/member), 'Stale installed preview member: '+member)
        self.assertEqual(_sha256(installed_extension/'Preview.css'),_sha256(REPO/'webapp/css/12-code.css'))
        installed_manifest = json.loads((installed_extension/'package.json').read_text('utf-8'))
        self.assertTrue(any(x.get('language')=='rivescript' for x in installed_manifest['contributes']['grammars']))
        for rel in ('markdown-language-features/package.json',
                    'html-language-features/package.json',
                    'mermaid-markdown-features/dist/browser/extension.js'):
            with self.subTest(staged_preview=rel):
                self.assertTrue((code / rel).is_file() and not (code / rel).is_symlink(),
                                f'Installed Code-OSS preview missing: {code / rel}')
        # The final Mac app refreshes the extension after copying the Web
        # producer tree. Verify that the refresh preserves the full PDF.js
        # dependency closure, not just the authored extension code.
        from host.codeoss.producer import PDFJS_VERSION, _pdfjs_ready
        pdf_root = self.builds / 'InteractiveFiction/CodeOSS'
        self.assertTrue(_pdfjs_ready(pdf_root), 'Setup PDF.js closure missing or invalid')
        source_pdf = pdf_root / 'PDFjs' / PDFJS_VERSION
        pdf_receipt = json.loads((source_pdf / 'receipt.json').read_text(encoding='utf-8'))
        installed_pdf = code / 'cinterforge-if/vendor/pdfjs'
        for rel, digest in pdf_receipt['files'].items():
            with self.subTest(staged_pdfjs=rel):
                path = installed_pdf / rel
                self.assertTrue(path.is_file() and not path.is_symlink(), f'Installed PDF.js member missing: {path}')
                self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), digest)
        from host.codeoss.producer import _validate_preview_babylon
        _validate_preview_babylon(code / "cinterforge-if/vendor/babylon")
        from host.codeoss.producer import PREVIEW_PACKAGES, _spreadsheet_ready, _spreadsheet_package_ready, _document_previews_ready, _preview_package_base
        self.assertTrue(_spreadsheet_ready(pdf_root), 'Setup spreadsheet closure missing or invalid')
        self.assertTrue(_document_previews_ready(pdf_root), 'Setup document preview closure missing or invalid')
        for name, version, required in PREVIEW_PACKAGES:
            staged = code / 'cinterforge-if/vendor' / name
            self.assertTrue(_spreadsheet_package_ready(staged, name, version, required), f'Installed {name} runtime invalid')
            source = _preview_package_base(pdf_root,name) / version / 'receipt.json'
            self.assertEqual((staged / 'receipt.json').read_bytes(), source.read_bytes())
        for rel in ('vscode-textmate/release/main.js',
                    'vscode-oniguruma/release/onig.wasm',
                    '@vscode/vscode-languagedetection/dist/lib/index.js'):
            path = embedded / 'CodeOSS/node_modules' / rel
            with self.subTest(staged_code_runtime=rel):
                self.assertTrue(path.is_file() and not path.is_symlink(),
                                f'Installed Code-OSS editor dependency missing: {path}')
        # The staged native app is lightweight. Its optional SDK remains
        # under the developer workspace, not a second Steam copy. Verify the
        # exact shared path via the staged runtime's developer lookup.
        python = embedded / 'Python/Environments/mac/arm64/cinterterminalenv/bin/python'
        webapp = embedded / f'Python/Host/mac/arm64/{self.release}/webapp'
        expected = (self.builds / 'Toolchains').resolve()
        env = dict(os.environ, CINTER_BUILDS_ROOT=str(self.builds),
                   CINTER_TERMINAL_RUNTIME_MODE='developer')
        code_check = ('from runtime.CinterForgeRuntimeBootstrap import sdk_root; '
                      'p=sdk_root(); print(str(p) if p else "MISSING")')
        probe = subprocess.run([str(python), '-B', '-c', code_check], cwd=webapp,
                               env=env, capture_output=True, text=True,
                               timeout=40, check=False)
        self.assertEqual(probe.returncode, 0,
                         'Shared DevTools resolver failed: ' + probe.stderr[-1000:])
        self.assertEqual(probe.stdout.strip(), str(expected),
                         'Runtime did not resolve Builds/Toolchains: ' + probe.stdout.strip())
        print('[TEST STAGE] PASS shared developer toolchains: ' + str(expected), flush=True)
        # A passing receipt or developer VM is not enough: exercise the real
        # signed binary installed in Steam and its own Python HTTP service.
        accept_native_ui(self.builds, launcher=app / 'Contents/MacOS/CinterForgeTerminal',
                         steamapps=steam)

    def test_09_real_bedrock_rosetta_network_console_and_shutdown(self):
        """Exercise the staged native Bedrock server with a disposable fixture."""
        test_linuxkit(REPO, offline=True)
        receipt = self.builds / 'Logs/CinterForgeTerminal/linuxkit-bedrock-acceptance.json'
        self.assertEqual(json.loads(receipt.read_text())['status'], 'passed')

    def test_10_real_guest_bash_vnc_and_clean_qemu_shutdown(self):
        """Exercise actual PTYs/viewers and verify MSI evidence in the same VM lifetime."""
        if not self.full_release:
            self.skipTest('Shared Linux/Windows guest acceptance runs in test all')
        result = run_managed_guest_acceptance(self.builds, require_msi='win' in self.receipt['targets'])
        self.assertEqual(result['status'], 'passed')
        self.assertTrue(all(value == 'passed' for value in result['checks'].values()))

    def test_11_native_elf_and_pe_staged_executables(self):
        """Read actual Linux/Windows binary headers from the Steam Stage."""
        from host.lifecycle.unpacked_release import status_four
        from host.lifecycle.universal_package import APP_ROOTS
        if not self.full_release:
            self.skipTest('Foreign executable acceptance runs in their explicit Test phases')
        stages = status_four(self.builds, targets=('linux', 'win'))['targets']
        for target, magic, exe in (
            ('linux', b'\x7fELF', 'CinterForge Terminal'),
            ('win', b'MZ', 'CinterForge Terminal.exe'),
        ):
            if target not in self.receipt['targets']:
                continue
            with self.subTest(target=target):
                root = Path(stages[target]['steam_root']) / APP_ROOTS[target] / exe
                self.assertTrue(root.is_file(), str(root))
                with root.open('rb') as stream:
                    self.assertEqual(stream.read(len(magic)), magic)



def load_tests(loader, tests, pattern):
    """Release gate contains only staged product checks; source checks remain directly callable."""
    suite = unittest.TestSuite()
    suite.addTests(loader.loadTestsFromTestCase(RealStagedSystemSmoke))
    if suite.countTestCases() > 50:
        raise RuntimeError('Smoke suite exceeds 50; consolidate substantial checks into fewer tests')
    return suite


if __name__ == '__main__':
    unittest.main()

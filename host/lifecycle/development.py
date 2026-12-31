"""Local Mac development orchestration. All producers retain their own lifecycle.

The Xcode build phase and CLI share this entry point. No acceptance, publication,
foreign-platform build or launch is part of assembly. Receipts are local only.
"""
from __future__ import annotations

import ast
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import zipfile

DEV = Path('Intermediates/CinterForgeTerminal/Dev')
APP = Path('Xcode/Products/Debug/CinterForge Terminal.app')
REQUIRED = ('CinterForgeServer', 'cinterforge-craftmaster', 'CinterForgeConverter',
            'CinterForgePlugins', 'CinterForgeWebApp', 'CinterForgeTerminal',
            'cinterforge-leveldb', 'CinterForgeCode', 'CinterForgeVoxel')
OPTIONAL = ('CinterForgeCompanion', 'cinterforge-webview', 'CinterForgeOS',
            'cinterforge_website')
IGNORED = {'.git', '__MACOSX', '.DS_Store', '__pycache__', 'node_modules',
           '.pytest_cache', '.venv', 'Icon\r'}


def report(message):
    print('[DEV] ' + message, flush=True)


def run(cwd, *arguments, env=None, foreground_service=False):
    args = [str(arg) for arg in arguments]
    report(f'{cwd.name}: ' + ' '.join(args))
    if not foreground_service:
        subprocess.run(args, cwd=cwd, env=env, check=True)
        return
    # The lifecycle log supervisor also receives Ctrl-C. Forward termination
    # to the service once and let its normal cleanup run before we exit.
    with subprocess.Popen(args, cwd=cwd, env=env, start_new_session=True) as process:
        stopping = False
        def request_stop(_signum, _frame):
            nonlocal stopping
            if not stopping and process.poll() is None:
                stopping = True
                process.send_signal(signal.SIGTERM)
        handlers = {sig: signal.signal(sig, request_stop) for sig in (signal.SIGINT, signal.SIGTERM)}
        try:
            code = process.wait()
        finally:
            for sig, handler in handlers.items():
                signal.signal(sig, handler)
        if code:
            raise subprocess.CalledProcessError(code, args)


def git_read(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args])


def pull(workspace):
    """Update only existing explicit CinterForge checkouts, never discard edits."""
    for name in (*REQUIRED, *OPTIONAL):
        root = workspace / name
        if not root.exists():
            report(f'SKIP absent checkout: {name} (clone manually if needed)')
            continue
        if root.is_symlink() or not root.is_dir():
            raise RuntimeError(f'Invalid checkout: {root}')
        actual = Path(os.fsdecode(git_read(root, 'rev-parse', '--show-toplevel').rstrip())).resolve()
        if actual != root.resolve():
            raise RuntimeError(f'Not an independent Git checkout: {root}')
        if git_read(root, 'status', '--porcelain=v1', '--untracked-files=all', '-z'):
            report(f'SKIP modified checkout: {name}')
            continue
        branch = os.fsdecode(git_read(root, 'rev-parse', '--abbrev-ref', 'HEAD').rstrip())
        if branch == 'HEAD':
            report(f'SKIP detached checkout: {name}')
            continue
        ref = 'refs/heads/' + branch
        refs = os.fsdecode(git_read(root, 'for-each-ref', '--format=%(refname)%09%(upstream)', ref))
        upstreams = dict(line.split('\t', 1) for line in refs.splitlines())
        if not upstreams.get(ref):
            report(f'SKIP checkout without upstream: {name} ({branch})')
            continue
        run(root, 'git', 'pull', '--ff-only')


def content(repo):
    for kind in ('stories', 'assets', 'content'):
        run(repo, repo / 'Cinter', 'setup', kind, 'internal')


def require_checkouts(workspace):
    """Report the entire required checkout set before any expensive work."""
    missing = [str(workspace / name) for name in REQUIRED
               if not (workspace / name).is_dir()]
    if missing:
        raise FileNotFoundError('Missing required local checkouts; clone manually:\n  ' +
                                '\n  '.join(missing))


def mac_devtools_ready(repo, builds):
    """Check the installed native Mac component, without acquiring anything.

    Accept either the native Setup manifest or the component installer receipt.
    The latter is workspace-local; Setup's manifest travels with the native
    toolchain, so another developer checkout need not download it again.
    Do not rehash the whole SDK or query the distribution on an ordinary Build.
    """
    from webapp.runtime.CinterForgePaths import application_root
    from host.mac.mac_bootstrap import SCHEMA as bootstrap_schema
    root = application_root() / 'Toolchains/mac'
    executables = {'cmake': 'cmake', 'ninja': 'ninja', 'python': 'python3', 'node': 'node',
                   'colima': 'colima', 'docker': 'docker', 'buildx': 'docker-buildx'}
    for name in executables.values():
        exe = root / 'env/bin' / name
        if (not exe.is_file() or not os.access(exe, os.X_OK) or
                not exe.resolve().is_relative_to(root.resolve())):
            report(f'Native Mac DevTools missing or not executable: {exe}')
            return False

    bootstrap_path = root / 'bootstrap.json'
    bootstrap = read_json(bootstrap_path) if not bootstrap_path.is_symlink() else None
    bootstrap_tools = bootstrap.get('tools') if isinstance(bootstrap, dict) else None
    bootstrap_valid = (isinstance(bootstrap, dict) and bootstrap.get('schema') == bootstrap_schema
                       and isinstance(bootstrap_tools, dict)
                       and all(isinstance(bootstrap_tools.get(name), str)
                               and bootstrap_tools[name] for name in executables))

    receipt_path = builds / 'Applications/CinterForgeTerminal/DevTools/current/mac/stage-receipt.json'
    receipt = read_json(receipt_path) if not receipt_path.is_symlink() else None
    sys.path.insert(0, str(repo / 'webapp'))
    try:
        from runtime.CinterForgeDevTools import _verify_native_devtools
        from runtime.CinterForgeSettings import FOUR_SCHEMA
        artifact = receipt.get('artifact') if isinstance(receipt, dict) else None
        files = receipt.get('files') if isinstance(receipt, dict) else None
        receipt_valid = (isinstance(receipt, dict) and receipt.get('schema') == FOUR_SCHEMA
                         and receipt.get('target') == 'devtools'
                         and isinstance(artifact, dict) and artifact.get('component') == 'mac'
                         and isinstance(files, dict)
                         and all(isinstance(files.get('DevTools/Builds/Toolchains/mac/env/bin/' + name), str)
                                 and len(files['DevTools/Builds/Toolchains/mac/env/bin/' + name]) == 64
                                 for name in executables.values()))
        if not (bootstrap_valid or receipt_valid):
            report(f'Native Mac DevTools have no valid Setup or component installation manifest: {root}')
            return False
        from webapp.runtime.CinterForgeNodeTools import repair_flattened_launchers
        # The old ZIP flattened npm's symlink. Repair that exact local
        # representation before probing, without downloading the SDK again.
        try:
            repair_flattened_launchers(root / 'env', files if receipt_valid else None)
        except (OSError, RuntimeError) as error:
            report(f'Managed Node launcher repair failed: {error}')
            return False
        return (_verify_native_devtools(receipt_path.parent)
                and _probe_devtools_versions(root, (('env/bin/colima', '--version'),
                    ('env/bin/docker', '--version'), ('env/bin/docker-buildx', 'version'))))
    finally:
        sys.path.pop(0)


def _probe_devtools_versions(root, commands):
    for relative, argument in commands:
        exe = root / relative
        if (not exe.is_file() or not os.access(exe, os.X_OK) or
                not exe.resolve().is_relative_to(root.resolve())):
            report(f'DevTools missing or not executable: {exe}')
            return False
        try:
            result = subprocess.run([str(exe), argument], capture_output=True,
                                    text=True, check=True, timeout=30)
        except (OSError, subprocess.SubprocessError) as error:
            report(f'DevTools version check failed: {exe}: {error}')
            return False
        lines = (result.stdout or result.stderr).strip().splitlines()
        if not lines:
            report(f'DevTools version check returned no output: {exe}')
            return False
        report(f'DevTools version check {exe.name}: {lines[0]}')
    return True


def mac_vm_tools_ready(repo, builds):
    """Check the separate VM-host package; never start a VM during preflight.

    Existing Setup-owned installations remain valid across developer checkouts.
    Check the exact managed executable paths rather than PATH/Homebrew tools.
    """
    from webapp.runtime.CinterForgePaths import application_root
    from host.mac.mac_bootstrap import _lima_signature_state
    root = application_root() / 'Toolchains/mac'
    commands = (('lima/bin/limactl', '--version'),
                ('linuxkit/bin/linuxkit', 'version'),
                ('qemu/bin/qemu-img', '--version'),
                ('qemu/bin/qemu-system-x86_64', '--version'))
    if not _probe_devtools_versions(root, commands):
        return False
    lima = root / 'lima/bin/limactl'
    if lima.is_symlink() or not (root / 'qemu/share/qemu').is_dir():
        report('Mac VM DevTools missing the managed Lima or QEMU runtime closure')
        return False
    try:
        signed, entitlements = _lima_signature_state(lima)
    except (OSError, RuntimeError) as error:
        report(f'Managed Lima signature check failed: {error}')
        return False
    if not signed or entitlements.get('com.apple.security.virtualization') is not True:
        report(f'Managed Lima missing verified virtualization entitlement: {lima}')
        return False
    return True


def require_dev_java_consent(builds, *, allow_prompt):
    """Check the owner's real installation receipt before starting Xcode.

    Consent belongs to CraftMaster, not Terminal. Do not acquire or launch
    Minecraft here, and never manufacture consent for a noninteractive build.
    """
    from host.lifecycle import craftmaster_dependency as craftmaster
    source = craftmaster.dependency_source(builds, 'cinterforge-craftmaster')
    owner = craftmaster.craftmaster_bedrock_module(builds, 'CinterForgeJava')
    cm = owner.provider(source / 'lifecycle', staged=False)
    root = builds / 'Applications/CinterForgeCraftMaster/Server/Java'
    if not cm.java_eula_accepted(root):
        if not allow_prompt or sys.stdin is None or not sys.stdin.isatty():
            raise RuntimeError('Minecraft Java EULA acceptance required; run ./Cinter build dev '
                               'in an interactive terminal before building in Xcode')
        cm.require_java_eula(root, interactive=True)
        if not cm.java_eula_accepted(root):
            raise RuntimeError('CraftMaster did not record valid Minecraft Java EULA acceptance')
    report('Minecraft Java EULA: accepted (CraftMaster installation receipt)')


def require_dev_webview(repo, builds, *, allow_install):
    """Provision the existing pinned native source before entering Xcode.

    This is a scoped Setup operation, not a release or foreign-platform build.
    Reuse the owner's exact source receipt; use the managed CA environment for
    acquisition. Xcode itself never repairs or downloads this dependency.
    """
    from host.lifecycle import webview
    from webapp.runtime.CinterForgePaths import application_root
    try:
        source = webview.provision(builds)
    except webview.SourceStageUnavailable:
        if not allow_install:
            raise
        python, env = managed_build_environment(application_root(), os.environ)
        env['CINTERFORGE_ROOT'] = str(application_root())
        report(f'WebView {webview.TAG}: provisioning required native source')
        run(repo, python, '-B', '-c',
            'from pathlib import Path; import sys; from host.lifecycle.webview import provision; '
            'provision(Path(sys.argv[1]), repair=True)', builds, env=env)
        source = webview.provision(builds)
    report(f'WebView {webview.TAG}: ready ({source})')
    return source


def require_dev_prerequisites(repo, builds, *, allow_install):
    """CLI provisions scoped inputs; direct Xcode is check-only."""
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise RuntimeError('Development Build currently requires an Apple Silicon Mac')
    require_checkouts(repo.parent)
    components = (('mac', 'Native Mac DevTools', mac_devtools_ready),
                  ('vm-mac', 'Mac VM DevTools', mac_vm_tools_ready))
    for component, label, ready in components:
        if ready(repo, builds):
            report(f'{label}: ready')
            continue
        command = f'./Cinter install devtools {component}'
        if not allow_install:
            raise RuntimeError(f'{label} missing or incomplete; run {command} in Terminal before building in Xcode')
        if sys.stdin is None or not sys.stdin.isatty():
            raise RuntimeError(f'{label} missing or incomplete; run {command} interactively '
                               f'or explicitly authorize installation with {command} --yes before building')
        report(f'{label} missing or incomplete. Install required {component} component now?')
        # The existing installer prints size and obtains consent before download.
        run(repo, repo / 'Cinter', 'install', 'devtools', component)
        if not ready(repo, builds):
            raise RuntimeError(f'{label} installation did not provide a usable toolchain')
        report(f'{label}: installed and verified')
    require_dev_java_consent(builds, allow_prompt=allow_install)
    if allow_install:
        builds.mkdir(parents=True, exist_ok=True)
    return require_dev_webview(repo, builds, allow_install=allow_install)


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                     prefix='receipt-', suffix='.json', delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump(value, stream, sort_keys=True, indent=2)
            stream.write('\n')
        except BaseException:
            temporary.unlink()
            raise
    os.replace(temporary, path)


def read_json(path, default=None):
    try:
        return json.loads(path.read_text(encoding='utf-8'))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def ignored(name):
    return name in IGNORED or name.startswith('._') or name.endswith('.pyc')


class Receipts:
    """Hash actual source/output bytes; cache unchanged file identities by stat.

    Added/deleted paths, content changes (including uncommitted edits) and
    externally modified generated files invalidate the appropriate owner phase.
    No Git commit, timestamp-only source identity or release receipt is required.
    """
    def __init__(self, root):
        self.root = root
        self.path = root / 'build_receipts.json'
        data = read_json(self.path, {}) or {}
        self.phases = data.get('phases', {}) if data.get('schema') == 1 else {}
        self.cache = data.get('files', {}) if data.get('schema') == 1 else {}
        self.seen = set()

    def _member(self, path):
        if path.is_symlink():
            return ['link', os.readlink(path)]
        stat = path.stat()
        key = str(path)
        identity = [stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns,
                    stat.st_mode, stat.st_ino, stat.st_dev]
        record = self.cache.get(key)
        if not record or record[0] != identity:
            record = [identity, sha(path)]
            self.cache[key] = record
        self.seen.add(key)
        return ['file', stat.st_mode & 0o777, record[1]]

    def fingerprint(self, paths, *, required=False):
        digest = hashlib.sha256()
        def add(key, value):
            digest.update(json.dumps([key, value], sort_keys=True).encode())
            digest.update(b'\n')
        for path in sorted(set(map(Path, paths)), key=str):
            if path.is_symlink() or path.is_file():
                add(str(path), self._member(path))
            elif path.is_dir():
                add(str(path), 'directory')
                for directory, subdirs, files in os.walk(path, followlinks=False):
                    base = Path(directory)
                    subdirs[:] = sorted(n for n in subdirs if not ignored(n))
                    for name in list(subdirs):
                        member = base / name
                        if member.is_symlink():
                            add(str(member), self._member(member))
                            subdirs.remove(name)
                    for name in sorted(n for n in files if not ignored(n)):
                        member = base / name
                        add(str(member), self._member(member))
            elif required:
                return None
            else:
                add(str(path), 'missing')
        return digest.hexdigest()

    def save(self):
        write_json(self.path, {'schema': 1, 'phases': self.phases, 'files': self.cache})

    def phase(self, name, inputs, outputs, action, *, verify=None):
        inputs, outputs = list(inputs), list(outputs)
        source = self.fingerprint(inputs)
        result = self.fingerprint(outputs, required=True)
        previous = self.phases.get(name)
        mismatches = verify() if verify is not None else []
        if mismatches:
            report(f'{name}: staged source mismatch: ' + ', '.join(mismatches))
        if not mismatches and result is not None and previous == {'source': source, 'output': result}:
            report(f'CURRENT {name}')
            return False
        report(f'BUILD {name}: ' + ('first local build' if previous is None else
               'inputs changed' if previous['source'] != source else
               'staged source mismatch' if mismatches else 'output missing or changed'))
        # Do not retain a success receipt if this phase fails or is interrupted.
        self.phases.pop(name, None)
        self.save()
        action()
        result = self.fingerprint(outputs, required=True)
        if result is None:
            raise RuntimeError(f'{name} did not produce required outputs: {outputs}')
        if verify is not None:
            mismatches = verify()
            if mismatches:
                raise RuntimeError(f'{name} produced stale files: ' + ', '.join(mismatches))
        # Owner builds can refresh their own generated inputs (e.g. IF Projects).
        self.phases[name] = {'source': self.fingerprint(inputs), 'output': result}
        self.save()
        return True


def plugins_setup_mismatches(report_path):
    """Never adopt a partial or host-only Plugins Setup receipt."""
    expected = ('database-dependencies', 'assistant-source', 'template-source',
                'acquisition', 'assistant-rags', 'topic-rags', 'card-model')
    try:
        result = json.loads(Path(report_path).read_text(encoding='utf-8'))
        tasks = result['completed']
        if (result['schema'] == 'cinterforge.plugins.owner-cutover.v1'
                and result['phase'] == 'setup' and result['ok'] is True
                and not result['remaining']
                and tuple(task['name'] for task in tasks) == expected
                and all(task['returncode'] == 0 for task in tasks)
                and [task['runtime'] for task in tasks] == ['host'] + ['Server CinterEnv'] * 5 + ['host']):
            return []
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return [str(report_path) + ' (incomplete or obsolete producer environment policy)']


def cleanup_stage_transaction(temporary):
    """Remove only a detached, caller-owned development transaction."""
    from host.lifecycle.server_sdk import import_member

    def validate(path):
        if path.is_symlink():
            raise RuntimeError(f'Unsafe development transaction: {path}')
        if path.is_dir():
            for member in path.iterdir():
                if member.name in ('.DS_Store', '__MACOSX') or member.name.startswith('._'):
                    continue
                if member.name not in ('Candidate', 'Previous') or not member.is_dir() or member.is_symlink():
                    raise RuntimeError(f'Unexpected development transaction member: {member}')

    import_member('Common.Hosting.filesystem').remove_generated_tree(
        temporary, report=report, validate=validate)


def replace_tree(destination, populate, *, scratch=None, preserve_name=False):
    """Verify a candidate before replacing a tree; retain a failed rollback.

    Installed apps must use private Builds scratch, not a directory visible
    alongside the live app. Renames must stay on the same filesystem.
    """
    destination = Path(destination)
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_symlink():
        raise RuntimeError(f'Unsafe development stage: {destination}')
    scratch = Path(scratch) if scratch is not None else destination.parent
    scratch.mkdir(parents=True, exist_ok=True)
    if scratch.stat().st_dev != destination.parent.stat().st_dev:
        raise RuntimeError(f'Development stage requires same-volume scratch: {scratch} and {destination.parent}')
    temporary = Path(tempfile.mkdtemp(prefix='dev-stage-', dir=scratch))
    candidate, backup = temporary / 'Candidate', temporary / 'Previous'
    if preserve_name:
        candidate.mkdir()
        candidate = candidate / destination.name
    committed = False
    try:
        populate(candidate)
        if destination.exists():
            destination.rename(backup)
        try:
            candidate.rename(destination)
        except BaseException:
            if backup.exists():
                backup.rename(destination)
            raise
        committed = True
    except BaseException as error:
        if backup.exists() and not committed:
            # A failed restore must never delete the only previous app.
            error.add_note(f'Previous installation retained at {backup}')
        else:
            try:
                cleanup_stage_transaction(temporary)
            except (OSError, RuntimeError) as cleanup_error:
                error.add_note(f'Development staging cleanup failed: {cleanup_error}')
        raise
    # Keep cleanup errors fatal; no successful receipt until cleanup completes.
    cleanup_stage_transaction(temporary)


def copy_current(source, destination):
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.is_file() and sha(source) == sha(destination):
        return
    from host.lifecycle.server_sdk import import_member
    with import_member('Common.Hosting.filesystem').generated_scratch(prefix='dev-copy-', dir=destination.parent, report=report) as temporary:
        candidate = Path(temporary) / destination.name
        shutil.copy2(source, candidate)
        os.replace(candidate, destination)


def staged_source_mismatches(pairs):
    """Compare executable source bytes directly, independent of cached stat identities."""
    return [str(staged) for source, staged in pairs
            if not source.is_file() or not staged.is_file() or staged.is_symlink()
            or sha(source) != sha(staged)]


def build_integrated_webapp(web, builds, site, hugo, env):
    """Require the WebApp producer to consume the same catalog we verify."""
    producer = web / 'tools/build_integrated_webapps.py'
    from host.lifecycle.webapp_dependency import BUNDLE
    catalog = builds / ('Packs/Manifest/plugins_distribution.json' if site == builds / BUNDLE
                        else 'Intermediates/Packs/manifest.json')
    if not catalog.is_file() or catalog.is_symlink():
        raise RuntimeError(f'Canonical Pack catalog missing or invalid: {catalog}')
    expected = sha(catalog)
    report(f'Integrated WebApp producer: {producer} sha256={sha(producer)}; '
           f'canonical Pack catalog sha256={expected}')
    run(web, sys.executable, '-B', producer, '--builds', builds,
        '--local-dev', site, '--hugo', hugo,
        '--collection-catalog-sha256', expected, env=env)


def integrated_hugo(native_root, env):
    hugo = shutil.which(env.get('CINTER_HUGO') or 'hugo', path=env.get('PATH'))
    if not hugo:
        for possible in (native_root / 'Tools/Hugo/bin/hugo', native_root / 'Tools/Hugo/hugo'):
            if possible.is_file() and os.access(possible, os.X_OK):
                hugo = str(possible)
                break
    if not hugo:
        raise RuntimeError('Hugo is missing from the prepared developer tools')
    return str(Path(hugo).resolve())


def integrated_webapp_inputs(web, builds, hugo, catalog):
    workspace = web.parent
    terminal = workspace / 'CinterForgeTerminal/webapp'
    plugins = workspace / 'CinterForgePlugins/Assistants'
    server = workspace / 'CinterForgeServer'
    sys.path.insert(0, str(server))
    try:
        from cf.hosted.store_catalog import catalog_path, load_catalog
        path = catalog_path()
        load_catalog(path)
    finally:
        sys.path.pop(0)
    return [web / name for name in ('config', 'content', 'layouts', 'static', 'Assets',
                                    'data', 'themes', 'archetypes', 'tools', 'runtime')] + [
        path, server / 'cf/hosted/store_catalog.py', server / 'cf/hosted/accounts.py',
        builds / 'CreativeSuite/Built/cfconverter/web/2026',
        workspace / 'cinterforge-craftmaster/terrain/studio',
        builds / 'Intermediates/Plugins/FAQ/Approved', catalog,
        builds / 'InteractiveFiction/CodeOSS/Web',
        builds / 'Applications/CinterForgeTerminal/Dependencies/Voxel/Web',
        builds / 'InteractiveFiction/CodeDemo',
        builds / 'InteractiveFiction/Dialogue/Runtime/2.2.1/StandardBrain',
        plugins / 'Cinter Assistant/PluginCode/SOURCE-Timestamp.js',
        plugins / 'Identifire/PluginCode', Path(hugo),
        Path(__file__), Path(__file__).with_name('webapp_dependency.py'),
        *[terminal / name for name in ('index.html', 'CinterForgeTerminal.js', 'client',
            'css', 'data', 'ocr', 'joshua', 'codeoss/CinterForgeCodeOSS.js')]]


def build_release_webapp(repo, builds):
    from host.lifecycle.webapp_dependency import BUNDLE, workspace_site_files
    from webapp.runtime.CinterForgePaths import application_root
    web = repo.parent / 'CinterForgeWebApp'
    env = dict(os.environ)
    hugo = integrated_hugo(application_root(), env)
    catalog = builds / 'Packs/Manifest/plugins_distribution.json'
    site = builds / BUNDLE
    state = Receipts(builds / 'Intermediates/WebApps')
    inputs = integrated_webapp_inputs(web, builds, hugo, catalog)
    def assemble():
        before = state.fingerprint(inputs)
        build_integrated_webapp(web, builds, site, hugo, env)
        if state.fingerprint(inputs) != before:
            raise RuntimeError('Native WebApp inputs changed during Build; no current Build receipt issued')
    state.phase('Native release WebApp', inputs, [site], assemble)
    workspace_site_files(builds)


def refresh_dev_documentation(state, repo, builds, runtime):
    from host.lifecycle.documentation import built_pdf, build_documentation, developer_browser_available
    pdf = built_pdf(builds)
    if not developer_browser_available(builds):
        report('Documentation PDF: no compatible installed Chrome/Edge or cached Playwright Chromium; '
               'using authored Markdown in development (no browser download)')
        return pdf
    server = repo.parent / 'CinterForgeServer'
    def verify():
        if not pdf.is_file() or pdf.is_symlink():
            return [str(pdf)]
        with pdf.open('rb') as stream:
            return [] if stream.read(5) == b'%PDF-' else [str(pdf)]
    state.phase('Documentation PDF', [repo / 'docs/Documentation',
                repo / 'host/lifecycle/documentation.py',
                server / 'cf/io/CinterMarkdownPDF.py', server / 'cf/io/CinterChromium.py', runtime],
                [pdf], lambda: build_documentation(repo, builds, developer=True), verify=verify)
    return pdf


def host_source_pairs(repo, host):
    # These three modules are explicitly supplied by the CraftMaster owner.
    owner_modules = {'CinterForgeBedrockAccess.py', 'CinterForgeBedrockProperties.py',
                     'CinterForgeBedrockConsent.py'}
    pairs = [(repo / 'host/worker.py', host / 'python/worker.py'),
             (repo / 'webapp/CinterForgeTerminal.py', host / 'webapp/CinterForgeTerminal.py')]
    pairs += [(source, host / source.relative_to(repo))
              for source in sorted((repo / 'webapp/runtime').glob('*.py'))
              if source.name not in owner_modules]
    pairs += [(source, host / source.relative_to(repo))
              for source in sorted((repo / 'webapp/client').glob('*.js'))]
    pairs += [(repo / name, host / name) for name in ('webapp/index.html', 'webapp/css/terminal.css')]
    return pairs


def clear_staged_runtime_bytecode(host):
    # Python can read an old timestamp/size-matching pyc even with -B. Only
    # remove derived caches from the executable staged source, not Python wheels.
    for directory in (host / 'webapp/runtime', host / 'webapp', host / 'python'):
        cache = directory / '__pycache__'
        if cache.is_dir() and not cache.is_symlink():
            from host.lifecycle.server_sdk import import_member
            import_member('Common.Hosting.filesystem').remove_generated_tree(cache, report=report)
        for member in directory.glob('*.pyc'):
            if member.is_file() and not member.is_symlink():
                member.unlink()


def mac_llama_policy(server):
    # Read the Server owner's literal policy, without importing its dependencies
    # into the Terminal build controller or duplicating its CMake recipe.
    producer = server / 'cf/build_cinterforge/runtime/developer_runtime_bundle.py'
    for node in ast.parse(producer.read_text(encoding='utf-8')).body:
        if isinstance(node, ast.Assign) and any(isinstance(target, ast.Name) and
                target.id == '_MAC_LLAMA_CMAKE_ARGS' for target in node.targets):
            value = ast.literal_eval(node.value)
            if isinstance(value, str) and value:
                return value
    raise RuntimeError(f'Missing Mac llama.cpp compiler policy: {producer}')


def environment_current(archive, server, profile):
    """Initial adoption of a matching owner Stage; consumers verify inventories."""
    try:
        with zipfile.ZipFile(archive) as payload:
            manifest = json.loads(payload.read('manifest.json'))
        inputs = manifest['inputs']
        if profile == 'CinterEnv':
            requirements = (server / 'requirements.txt').read_text(encoding='utf-8')
            if (inputs.get('requirements_sha256') != hashlib.sha256(requirements.encode()).hexdigest()
                    or inputs.get('llama_cpp_cmake_args') != mac_llama_policy(server)):
                return False
        return (manifest['profile'] == profile and manifest['version'] == '0.1.0'
                and inputs['platform'] == 'mac' and inputs['arch'] == 'arm64')
    except (OSError, KeyError, ValueError, zipfile.BadZipFile):
        return False


def managed_build_environment(native_root, parent):
    """Bind developer Build to the installed Python and relocated CA bundle.

    Conda/OpenSSL may retain its producer's compiled-in CA path after the
    toolchain is copied to another Mac. Use the installed bundle explicitly;
    honor a caller-supplied CA file for environments with private trust roots.
    Check the trust store locally, not with a network request on every Build.
    """
    prefix = Path(native_root) / 'Toolchains/mac/env'
    python = prefix / 'bin/python3'
    if not python.is_file() or not os.access(python, os.X_OK):
        raise RuntimeError(f'Managed developer Python is missing: {python}')
    env = dict(parent)
    for name in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
        env.pop(name, None)
    env['PATH'] = str(prefix / 'bin') + os.pathsep + env.get('PATH', '')
    supplied = env.get('SSL_CERT_FILE')
    managed = not supplied or supplied == env.get('CINTERFORGE_MANAGED_CA_FILE')
    if supplied:
        ca = Path(supplied).expanduser().resolve()
    else:
        candidates = (prefix / 'ssl/cacert.pem', prefix / 'ssl/cert.pem',
                      prefix / 'lib/python3.11/site-packages/certifi/cacert.pem')
        ca = next((p.resolve() for p in candidates if p.is_file()
                   and p.resolve().is_relative_to(prefix.resolve())), None)
        if ca is None:
            raise RuntimeError(f'Managed DevTools CA bundle is missing under {prefix}; '
                               'repair the native Mac DevTools component before building')
    if not ca.is_file():
        raise RuntimeError(f'Developer TLS certificate bundle is missing: {ca}')
    env['SSL_CERT_FILE'] = str(ca)
    if managed:
        env['CINTERFORGE_MANAGED_CA_FILE'] = str(ca)
    else:
        env.pop('CINTERFORGE_MANAGED_CA_FILE', None)
    subprocess.run([str(python), '-I', '-B', '-c',
                    'import os, ssl; c=ssl.create_default_context(cafile=os.environ["SSL_CERT_FILE"]); '
                    'assert c.cert_store_stats()["x509_ca"] > 0, "Empty CA trust store"'],
                   env=env, check=True)
    report(f'Managed Build Python: {python}')
    report(f'Developer TLS CA bundle: {ca}')
    return python, env


def native_owner_environment(parent):
    """Keep Xcode target-specific search paths out of independent producers.

    Preserve DEVELOPER_DIR so a GUI Build uses that Xcode installation, rather
    than silently switching to the machine's Command Line Tools selection.
    """
    env = dict(parent)
    for name in ('SDKROOT', 'CPATH', 'C_INCLUDE_PATH', 'CPLUS_INCLUDE_PATH',
                 'OBJC_INCLUDE_PATH', 'LIBRARY_PATH', 'COMPILER_PATH',
                 'GCC_EXEC_PREFIX', 'CC', 'CXX', 'CFLAGS', 'CXXFLAGS',
                 'CPPFLAGS', 'LDFLAGS', 'OBJCFLAGS', 'OBJCXXFLAGS'):
        env.pop(name, None)
    sdk_path = subprocess.check_output(
        ['/usr/bin/xcrun', '--sdk', 'macosx', '--show-sdk-path'],
        env=env, text=True).strip()
    if not sdk_path:
        raise RuntimeError('xcrun did not report the native macOS SDK')
    sdk = Path(sdk_path).resolve()
    if not (sdk / 'usr/lib/libc++.tbd').is_file():
        raise RuntimeError(f'Incomplete macOS SDK: {sdk}')
    env['SDKROOT'] = str(sdk)
    report(f'Native owner SDK: {sdk}')
    return env


def prepare_plugin_python(converter, interpreter, env):
    """Use the existing Converter Setup owner for this exact Plugins Python.

    A database output receipt does not establish that the current interpreter
    has the build-only dependencies. Setup installs only missing packages.
    """
    interpreter = Path(interpreter)
    if not interpreter.is_file():
        raise RuntimeError(f'Missing Plugins producer Python: {interpreter}')
    run(converter, interpreter, '-B', converter / 'build.py',
        'setup-databases', env=env)


def installed_dev_app(native_root):
    from host import HOST_RELEASE
    return (Path(native_root) / 'Applications/macOS/CinterForge Terminal'
            / HOST_RELEASE / APP.name)


def development_product(builds, source):
    """Validate the assembled local app before signing or copying it."""
    from host import HOST_RELEASE
    import plistlib

    builds, source = Path(builds).resolve(), Path(source).resolve()
    if not source.is_relative_to(builds / 'Xcode/Products') or source.name != APP.name:
        raise RuntimeError(f'Unexpected development product: {source}')
    marker = source / 'Contents/Resources/DeveloperBuilds.txt'
    if marker.read_text(encoding='utf-8').rstrip('\n') != str(builds):
        raise RuntimeError(f'Development product has wrong Builds location: {marker}')
    with (source / 'Contents/Info.plist').open('rb') as stream:
        info = plistlib.load(stream)
    if (info.get('CFBundleVersion') != HOST_RELEASE or
            info.get('CFBundleExecutable') != 'CinterForgeTerminal' or
            not (source / 'Contents/MacOS/CinterForgeTerminal').is_file()):
        raise RuntimeError(f'Invalid development application: {source}')
    return builds, source


def finalize_development_app(builds, source, native_root=None):
    """Seal the final Debug bundle after Xcode has processed its Info.plist.

    The native executable is supplied by a script phase, not Xcode's linker.
    Xcode may consider its own signing task current even after that script
    replaces the executable or resources. Explicitly sign the final bundle
    in the scheme post-action, then stage only verified signed bytes.
    """
    from host.mac.mac_app import _codesign, _verify_signature

    builds, source = development_product(builds, source)
    entitlements = Path(__file__).resolve().parents[2] / 'app/build/xcode/Debug.entitlements'
    if not entitlements.is_file():
        raise RuntimeError(f'Missing development signing entitlements: {entitlements}')
    state = Receipts(builds / DEV / 'Signing')

    def sign():
        _codesign(['--force', '--sign', '-', '--timestamp=none',
                   '--entitlements', str(entitlements), str(source)])
        _verify_signature(source)

    if not state.phase('Signed development app', [source, entitlements, Path(__file__)],
                       [source], sign):
        _verify_signature(source)
    return stage_development_app(builds, source, native_root)


def stage_development_app(builds, source, native_root=None):
    """Copy the verified signed local product, not a published release package."""
    from webapp.runtime.CinterForgePaths import application_root

    builds, source = development_product(builds, source)
    destination = installed_dev_app(application_root(native_root, create=True))
    if any(p.is_symlink() for p in (destination, *destination.parents)):
        raise RuntimeError(f'Unsafe installed development application: {destination}')
    state = Receipts(builds / DEV / 'Installation')
    def verify(app):
        subprocess.run(['/usr/bin/codesign', '--verify', '--deep', '--strict', str(app)], check=True)
    def install():
        verify(source)
        def populate(candidate):
            run(source.parent, '/usr/bin/ditto', source, candidate)
            verify(candidate)
        replace_tree(destination, populate, scratch=state.root / 'Transactions')
    state.phase('Installed development app', [source, Path(__file__)],
                [destination], install)
    (destination.parent / 'stage-receipt.json').unlink(missing_ok=True)
    report(f'Installed development application: {destination}')
    return destination


def require_stopped_developer_runtime():
    """Cover earlier apps without the lifetime lock, before expensive work."""
    for port in (20300, 20380):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as connection:
            connection.settimeout(0.25)
            if connection.connect_ex(('127.0.0.1', port)) == 0:
                raise RuntimeError(f'Runtime port {port} is active; quit Terminal or stop debug dev '
                                   'before rebuilding. No running process was terminated.')


def assemble(repo, builds, destination):
    if platform.system() != 'Darwin' or platform.machine() != 'arm64':
        raise RuntimeError('Development Build currently requires an Apple Silicon Mac')
    repo, builds, destination = map(Path.resolve, (repo, builds, destination))
    if builds != repo.parent / 'Builds' or not destination.is_relative_to(builds / 'Xcode/Products'):
        raise RuntimeError('Development app must be under sibling Builds/Xcode/Products')
    if destination.name != APP.name:
        raise RuntimeError(f'Unexpected development app name: {destination}')
    from webapp.runtime.CinterForgeCardService import developer_stage_lock
    with developer_stage_lock(builds, exclusive=True):
        require_stopped_developer_runtime()
        return _assemble_stopped(repo, builds, destination)


def _assemble_stopped(repo, builds, destination):
    workspace = repo.parent
    webview_source = require_dev_prerequisites(repo, builds, allow_install=False)
    from host import HOST_RELEASE
    from webapp.runtime.CinterForgePaths import application_root, projects_root
    from host.lifecycle import assets_dependency as assets
    from host.lifecycle import craftmaster_dependency as craftmaster
    from host.codeoss import producer as codeoss
    from host.lifecycle.card_service_dependency import stage_card_service, stage_card_application, stage_card_catalog
    native_root = application_root(create=True)
    dev = builds / DEV
    dev.mkdir(parents=True, exist_ok=True)
    state = Receipts(dev)
    server = workspace / 'CinterForgeServer'
    converter = workspace / 'CinterForgeConverter'
    cm = workspace / 'cinterforge-craftmaster'
    plugins = workspace / 'CinterForgePlugins'
    web = workspace / 'CinterForgeWebApp'
    env = dict(native_owner_environment(os.environ), CINTER_BUILDS_ROOT=str(builds),
               CINTERFORGE_ROOT=str(native_root), CINTERFORGE_LOCAL_DEV='1',
               CINTER_XCODE_DEBUG_NATIVE='1', PYTHONDONTWRITEBYTECODE='1',
               CINTERFORGE_SETUP_DISABLE_UPLOADS='1')
    env.pop('CINTER_MAC_SIGN_IDENTITY', None)
    env.pop('CINTER_MAC_NOTARY_PROFILE', None)
    _, env = managed_build_environment(native_root, env)
    # In-process owner helpers use urllib too; this affects only the build process.
    os.environ['SSL_CERT_FILE'] = env['SSL_CERT_FILE']
    mac_bin = native_root / 'Toolchains/mac/env/bin'
    def owner(root, *args, entry='Cinter'):
        run(root, root / entry, *args, env=env)
    def phases(root, target, *steps, entry='Cinter'):
        for step in steps:
            owner(root, step, target, entry=entry)
    # Server SDK is independently authored and consumed by CraftMaster/Host.
    server_sdk = builds / 'Applications/CinterForgeServer/ServerSDK/Stage/ServerSDK'
    state.phase('Server SDK', [server / 'ServerSDK', server / 'cf/build_cinterforge/runtime/server_sdk.py'],
                [server_sdk, server_sdk / 'Manifest.json'],
                lambda: phases(server, 'serversdk', 'build', 'stage'))
    stage = builds / 'Applications/CinterForgeServer/Staged/0.1.0/Environments/mac/arm64'
    runtime, cinter = stage / 'RuntimeEnv.zip', stage / 'CinterEnv.zip'
    runtime_owner = builds / 'Applications/CinterForgeServer/Environments/mac/arm64/RuntimeEnv.zip'
    recipes = [server / 'requirements.txt',
               server / 'cf/build_cinterforge/runtime/developer_runtime_bundle.py',
               server / 'ServerSDK/Common/Hosting/filesystem.py',
               server / 'ServerSDK/Common/Hosting/portable_python.py',
               server / 'cf/build_cinterforge/runtime/third_party_web_tools.py',
               server / 'cf/build_cinterforge/interactiveFiction',
               server / 'cf/ifserver/maintenance/install']
    environment_outputs = [runtime, cinter, runtime_owner]
    # Never accept a prior full Mac environment built with a different wheel policy.
    # This also covers an existing receipt, not just the first local adoption.
    producer = server / 'cf/build_cinterforge/runtime/developer_runtime_bundle.py'
    report(f'Server environment producer: {producer} sha256={sha(producer)}')
    report(f'Mac llama.cpp policy: {mac_llama_policy(server)}')
    if 'Server environments' in state.phases and not environment_current(cinter, server, 'CinterEnv'):
        report('Server environments: existing CinterEnv policy/requirements mismatch')
        state.phases.pop('Server environments', None)
    # Adopt existing valid Stage once instead of rebuilding multi-GB environments.
    if ('Server environments' not in state.phases and runtime_owner.is_file()
            and environment_current(runtime, server, 'RuntimeEnv')
            and environment_current(cinter, server, 'CinterEnv')
            and sha(runtime_owner) == sha(runtime)):
        state.phases['Server environments'] = {
            'source': state.fingerprint(recipes),
            'output': state.fingerprint(environment_outputs, required=True)}
        state.save()
    state.phase('Server environments', recipes, environment_outputs,
                lambda: phases(server, 'mac', 'setup', 'build', 'stage'),
                verify=lambda: [] if environment_current(cinter, server, 'CinterEnv')
                else [str(cinter) + ' (Mac wheel policy/requirements)'])
    # These are the existing runtime/CodeOSS/Voxel producers, not release packaging.
    # Existing native owner functions read their local environment contract.
    old_env = {key: os.environ.get(key) for key in set(env) | set(os.environ)
               if os.environ.get(key) != env.get(key)}
    for key in old_env:
        if key not in env:
            os.environ.pop(key, None)
    os.environ.update(env)
    try:
        sys.path.insert(0, str(repo / 'webapp'))
        from runtime.CinterForgeDevTools import prepare_runtime_environment
        runtime_root = builds / 'Applications/CinterForgeServer/Installed/mac/arm64/RuntimeEnv'
        state.phase('RuntimeEnv local materialization', [runtime, repo / 'webapp/runtime/CinterForgeDevTools.py'],
                    [runtime_root, builds / 'InteractiveFiction/Blockbench'],
                    lambda: prepare_runtime_environment(builds, 'mac'))
        # The same account artifact producer used by ordinary WebApp Run.
        # No UCReg database is created or opened by Build.
        run(web, sys.executable, '-B', web / 'Cinter', 'prepare', 'local', env=env)
        documentation_pdf = refresh_dev_documentation(state, repo, builds, runtime)
        from host.python.portable_python import provision
        py = builds / 'Python/Environments/mac/arm64/cinterterminalenv'
        state.phase('Host Python', [server_sdk / 'Common/Hosting/portable_python.py', repo / 'host/python/portable_python.py'],
                    [py / 'bin/python', py / 'cinterforge-requirements.json'],
                    lambda: provision(builds, 'mac', 'arm64'))
        if not codeoss.codeoss_setup_ready(repo):
            codeoss.provision_codeoss(repo)
        codeoss.ensure_codeoss(repo)
        if not assets.voxel_setup_ready(builds):
            assets.provision_voxel_browser(builds)
        assets.build_voxel_browser(builds)
        # CraftMaster's own resource freshness / stage checks remain authoritative.
        craftmaster.setup_craftmaster(builds, targets=('mac',))
        craftmaster.build_craftmaster(builds, targets=('mac',))
        craftmaster.stage_developer_java(builds)
    finally:
        sys.path.remove(str(repo / 'webapp'))
        for key, old in old_env.items():
            if old is None:
                os.environ.pop(key, None)
            else:
                os.environ[key] = old
    cm_stage = builds / 'Applications/CinterForgeCraftMaster/Stage/mac'
    cm_sdk = builds / 'Applications/CinterForgeCraftMaster/RuntimeSDK/Stage/RuntimeSDK'
    # Bind the Plugins shell entry point and database Setup to the same interpreter.
    env['PYTHON'] = str(mac_bin / 'python3')
    prepare_plugin_python(converter, Path(env['PYTHON']), env)
    # Plugins owns prepared databases, RAGs and Cards. Setup is scoped to missing
    # prerequisites or changed Setup recipes; ordinary code edits do not acquire.
    setup_inputs = [plugins / 'pipeline/setup', plugins / 'RAG',
                    plugins / 'pipeline/production.py', plugins / 'lifecycle.py', cinter,
                    plugins / 'pipeline/build/models/input', converter / 'build.py',
                    converter / 'build/databases', builds / 'Templates/RAG']
    setup_report = builds / 'Intermediates/Plugins/OwnerCutover/setup.json'
    setup_outputs = [setup_report, builds / 'Intermediates/Plugins/source_index.json',
                     builds / 'Packs/Built/Catalog', builds / 'Intermediates/RAG']
    # Existing producer input inventory is acceptable on first dev invocation.
    if not (builds / 'Databases').is_dir():
        state.phases.pop('Plugins Setup', None)
    if ('Plugins Setup' not in state.phases and (builds / 'Databases').is_dir()
            and not plugins_setup_mismatches(setup_report)
            and state.fingerprint(setup_outputs, required=True) is not None):
        state.phases['Plugins Setup'] = {'source': state.fingerprint(setup_inputs),
                                       'output': state.fingerprint(setup_outputs, required=True)}
        state.save()
    state.phase('Plugins Setup', setup_inputs, setup_outputs,
                lambda: owner(plugins, 'setup', 'plugins'),
                verify=lambda: plugins_setup_mismatches(setup_report))
    local_manifest = dev / 'plugins_local.json'
    pack_stage = builds / 'Packs/Staged'
    approved = builds / 'Intermediates/Plugins/FAQ/Approved'
    card_sources = [plugins, builds / 'Templates/SVG', builds / 'Templates/RAG',
                    builds / 'RAG', projects_root(), native_root / 'Assets/IFArtwork',
                    server / 'cf/io', server / 'cf/ifserver', runtime,
                    cm_sdk, builds / 'Packs/Built/Catalog', builds / 'Databases']
    pack_catalog = builds / 'Intermediates/Packs/manifest.json'
    card_outputs = [local_manifest, pack_catalog, builds / 'Templates/Output', pack_stage,
                    builds / 'Intermediates/Packs/PackMasters',
                    builds / 'Templates/Manifest/template_generation_report.json',
                    builds / 'Packs/Manifest/pack_dlc_manifest.json', approved,
                    builds / 'Packs/Manifest/installer_products.json']
    def build_plugins():
        owner(plugins, 'build', 'plugins')
        owner(plugins, 'stage', 'plugins', '--local-catalog', str(local_manifest))
    state.phase('Plugins Build/Stage', card_sources, card_outputs, build_plugins)
    # Full developer mode installs every prepared model and provider database
    # in the same native roots used by the released runtime. Production
    # acquisition and entitlements remain separate.
    state.phase('Plugins native development installation',
                [plugins / 'pipeline/development_install.py', plugins / 'pipeline/payloads.py',
                 plugins / 'pipeline/build/models/model_pipeline.py',
                 plugins / 'pipeline/build/models/input/HuggingFace.csv',
                 converter / 'build.py', builds / 'Packs/Built/Catalog', builds / 'Databases'],
                [native_root / 'Models/BuiltIn', native_root / 'Models/Downloaded', native_root / 'DataSources'],
                lambda: owner(plugins, 'setup', 'dev', '--prepared-only'))
    # Converter's own web producer; native code is a separate dirty scope.
    vendor = builds / 'Dependencies/Babylon/9.26.1'
    if not all((vendor / name).is_file() for name in ('babylon.js', 'babylonjs.loaders.min.js')):
        owner(converter, 'setup', 'web', entry='CC')
    converter_native = builds / 'CreativeSuite/Built/cfconverter/mac/2026/Output'
    native_inputs = [converter / 'src', converter / 'CMakeLists.txt', converter / 'build/mac',
                     converter / 'build/shared', converter / 'web/desktop',
                     converter / 'api/suite_formats.py',
                     builds / 'CreativeSuite/SDKs/cfconverter/mac/manifest.json']
    if not (converter_native / 'Converter').is_file():
        owner(converter, 'setup', 'mac', entry='CC')
    state.phase('Converter native', native_inputs,
                [converter_native / 'Converter', converter_native / 'ConverterDesktop',
                 converter_native / 'build-receipt.json', converter_native.parent / 'caps.json'],
                lambda: owner(converter, 'build', 'mac', '--local-dev', entry='CC'))
    converter_web = builds / 'CreativeSuite/Built/cfconverter/web/2026'
    state.phase('Converter WebApp', [converter / 'web', converter / 'api', converter / 'ConverterAPI.py',
                converter / 'ConverterLocalServer.py', converter / 'build/shared/package.py', vendor],
                [converter_web, converter_web / 'manifest.json'],
                lambda: (owner(converter, 'build', 'web', '--local-dev', entry='CC'),
                         owner(converter, 'stage', 'web', entry='CC')))
    # Same integrated Hugo builder, explicit local output. No corporate site or ZIP.
    hugo = integrated_hugo(native_root, env)
    site = dev / 'WebApp'
    web_inputs = integrated_webapp_inputs(web, builds, hugo, pack_catalog)
    web_source_pairs = [(web / 'static' / name, site / 'websites/dev' / name)
                        for name in ('Code/CinterForge.js', 'Code/Workspaces/Workspaces.json',
                                     'Code/Workspaces/Universe/Universe.js',
                                     'Code/Workspaces/Forge/Forge.js',
                                     'Code/Workspaces/Collection/Collection.js',
                                     'Code/Workspaces/Vault/Vault.js',
                                     'Code/Workspaces/Vault/Vault.json',
                                     'Code/Workspaces/Identifire/Identifire.js')]
    web_source_pairs += [(pack_catalog, site / 'websites/dev' / name)
                         for name in ('Code/Workspaces/Collection/cinterforge_packs.json',
                                      'data/cinterforge_packs.json')]
    state.phase('Integrated WebApp', web_inputs,
                [site, site / 'websites/dev/index.html', site / 'websites/dev/cinterforge-web-components.json',
                 site / 'websites/dev/Code/Workspaces/Vault/Vault.html'],
                lambda: build_integrated_webapp(web, builds, site, hugo, env),
                verify=lambda: staged_source_mismatches(web_source_pairs))
    # Extract CinterEnv only when its bytes or extracted files change. Source and
    # Catalog updates use the existing Card Service producer's small substeps.
    service = dev / 'CardService'
    service_builder = repo / 'host/lifecycle/card_service_dependency.py'
    from host.lifecycle.card_service_dependency import MODEL_ACQUISITION_FILES
    service_source = [server / 'CinterCore.py', server / 'cf', server / 'ServerSDK', service_builder,
                      repo / 'webapp/runtime/CinterForgeOfflineCatalog.py']
    service_source += [server.parent / 'CinterForgePlugins' / name for name in MODEL_ACQUISITION_FILES]
    service_source += sorted((plugins / 'Assistants').glob('*/PluginCode/*.js'))
    def full_service():
        stage_card_service(builds, 'mac', 'arm64', service, local_manifest=local_manifest,
                           reuse_environment=True)
    refreshed = state.phase('Card Service environment', [cinter, service_builder],
                            [service / 'python', service / 'launch.json'], full_service)
    app_outputs = [service / 'Application', service / 'Application/CinterCore.py']
    catalog_outputs = [service / 'Catalog', service / 'Catalog/cinterforge_catalog_metadata.json']
    catalog_inputs = [local_manifest, builds / 'Templates/Output', pack_stage, service_builder,
                      plugins / 'Templates/Ownership.json', server / 'cf/io/CinterPluginCatalog.py']
    if refreshed:
        for name, inputs, outputs in (('Card Service source', service_source, app_outputs),
                                     ('Card Service Catalog', catalog_inputs, catalog_outputs)):
            state.phases[name] = {'source': state.fingerprint(inputs),
                                  'output': state.fingerprint(outputs, required=True)}
        state.save()
    state.phase('Card Service source', service_source, app_outputs,
                lambda: replace_tree(service / 'Application', lambda dest: stage_card_application(server, dest)),
                verify=lambda: staged_source_mismatches([(server / 'CinterCore.py',
                                                         service / 'Application/CinterCore.py')]))
    state.phase('Card Service Catalog', catalog_inputs, catalog_outputs,
                lambda: replace_tree(service / 'Catalog', lambda dest: stage_card_catalog(builds, dest, local_manifest=local_manifest)))
    # Existing Host CMake and Stage, no release app or distribution signing.
    host_build = builds / 'Intermediates/PythonHost/mac/arm64/cmake'
    native_outputs = [host_build / 'CMakeCache.txt', host_build / 'CinterForgeTerminal',
                      host_build / 'libCinterForgePythonHost.a',
                      host_build / 'libCinterForgePythonHost.dylib',
                      host_build / 'cinter-python-host', host_build / 'cinter-python-host-smoke',
                      host_build / 'cinter-host-utilities-smoke', host_build / 'cinter-zeroconf',
                      host_build / 'cinter-zeroconf-smoke']
    # CMake's application output is configured to the existing root directory.
    native_inputs = [repo / 'app/src', repo / 'app/include', repo / 'CMakeLists.txt',
                     repo / 'host/python/manager.py', repo / 'host/lifecycle/webview.py',
                     webview_source / 'manifest.json']
    state.phase('Terminal native', native_inputs, native_outputs,
                lambda: owner(repo, 'host', 'build', '--application-shell'))
    # Asset engine can change without recompiling native C++.
    state.phase('Terminal assets', [*(repo / 'webapp' / relative for relative in assets._SOURCE_LOCATIONS.values()),
                 repo / 'host/lifecycle/assets_dependency.py',
                 assets.voxel_root(builds) / 'Web'], [assets.release_root(builds)],
                 lambda: run(repo, sys.executable, '-B', '-c',
                             'from pathlib import Path; import sys; from host.lifecycle.assets_dependency import build_asset_engine; build_asset_engine(Path(sys.argv[1]))',
                             builds, env=env))
    host = builds / 'Python/Host/mac/arm64' / HOST_RELEASE
    source_pairs = host_source_pairs(repo, host)
    if documentation_pdf.is_file():
        source_pairs.append((documentation_pdf, host / 'webapp/data' / documentation_pdf.name))
    state.phase('Terminal Host Stage', [repo / 'Cinter', repo / 'host', repo / 'webapp',
                repo / 'docs/Documentation', documentation_pdf, *native_outputs, cm_stage, server_sdk, assets.release_root(builds)],
                [host, host / 'manifest.json', host / 'bin/CinterForgeTerminal'],
                lambda: owner(repo, 'host', 'stage'),
                verify=lambda: staged_source_mismatches(source_pairs))
    clear_staged_runtime_bytecode(host)
    resources = destination / 'Contents/Resources'
    resources.mkdir(parents=True, exist_ok=True)
    copy_current(host / 'bin/CinterForgeTerminal', destination / 'Contents/MacOS/CinterForgeTerminal')
    release_hint = resources / 'HostRelease.txt'
    if not release_hint.is_file() or release_hint.read_text() != HOST_RELEASE + '\n':
        release_hint.write_text(HOST_RELEASE + '\n', encoding='utf-8')
    marker = resources / 'DeveloperBuilds.txt'
    if not marker.is_file() or marker.read_text(encoding='utf-8') != str(builds) + '\n':
        marker.write_text(str(builds) + '\n', encoding='utf-8')
    from host.mac.mac_app import build_icns
    icon = repo / 'app/build/resources/AppIcon.png'
    state.phase('Application icon ' + str(destination), [icon], [resources / 'AppIcon.icns'],
                lambda: build_icns(icon, resources / 'AppIcon.icns', builds))
    # Old Xcode assembly copied a full release payload. Development uses only
    # external Builds; retire only that known generated directory.
    embedded = resources / 'Builds'
    if embedded.is_dir() and not embedded.is_symlink():
        from host.lifecycle.server_sdk import import_member
        import_member('Common.Hosting.filesystem').remove_generated_tree(embedded, report=report)
    report(f'Assembly ready: {destination}')


def command(repo, builds, argv):
    repo, builds = Path(repo), Path(builds)
    if argv[0] == 'pull':
        pull(repo.parent)
        return 0
    if argv[0] == 'content':
        content(repo)
        return 0
    if argv[0] == 'all':
        require_dev_prerequisites(repo, builds, allow_install=True)
        for operation in ('pull', 'content'):
            run(repo, repo / 'Cinter', operation, 'dev')
        # All is the explicit online refresh. Ordinary Xcode/Build stays offline
        # with respect to Minecraft release discovery. Fresh owner Setup checks
        # releases itself when no Setup receipt exists yet.
        from host.lifecycle.craftmaster_dependency import refresh_craftmaster_java
        refresh_craftmaster_java(builds)
        run(repo, repo / 'Cinter', 'build', 'dev')
        return 0
    if argv[:2] == ['run', 'local']:
        # The WebApp lifecycle owns account/runtime preparation. Use the
        # current launcher interpreter for dispatch only; no native Build.
        owner = repo.parent / 'CinterForgeWebApp'
        if not (owner / 'Cinter').is_file():
            raise RuntimeError('Current sibling CinterForgeWebApp source required for run local')
        run(owner, sys.executable, '-B', owner / 'Cinter', *argv)
        return 0
    if platform.system() != 'Darwin':
        raise RuntimeError('Development application Build/Run/Debug requires macOS')
    if argv[0] == 'build':
        # Do not spend minutes building only to discover the previous process
        # is still importing from the staged interpreter.
        from webapp.runtime.CinterForgeCardService import developer_stage_lock
        with developer_stage_lock(builds, exclusive=True):
            require_stopped_developer_runtime()
        require_dev_prerequisites(repo, builds, allow_install=True)
        from webapp.runtime.CinterForgePaths import application_root
        python, build_env = managed_build_environment(application_root(), os.environ)
        run(repo, '/usr/bin/xcodebuild', '-project', repo / 'app/CinterForgeTerminal.xcodeproj',
            '-scheme', 'CinterForge Terminal', '-configuration', 'Debug',
            '-destination', 'platform=macOS,arch=arm64',
            'CONFIGURATION_BUILD_DIR=' + str(builds / APP.parent),
            'CINTER_DEV_PYTHON=' + str(python), 'build', env=build_env)
        if not (builds / APP / 'Contents/MacOS/CinterForgeTerminal').is_file():
            raise RuntimeError('Xcode did not produce the development application')
        stage_development_app(builds, builds / APP)
        report(f'Xcode app: {builds / APP}')
        return 0
    run(repo, repo / 'Cinter', 'build', 'dev')
    from webapp.runtime.CinterForgePaths import application_root
    app = installed_dev_app(application_root())
    if argv[0] == 'run':
        run(repo, '/usr/bin/open', app)
    elif argv[0] == 'debug':
        # Use the same staged service as the native app, without a WebView.
        from host import HOST_RELEASE
        python = builds / 'Python/Environments/mac/arm64/cinterterminalenv/bin/python'
        service = builds / 'Python/Host/mac/arm64' / HOST_RELEASE / 'webapp/CinterForgeTerminal.py'
        env = dict(os.environ, CINTER_TERMINAL_RUNTIME_MODE='developer',
                   CINTER_BUILDS_ROOT=str(builds.resolve()), PYTHONDONTWRITEBYTECODE='1')
        for name in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
            env.pop(name, None)
        run(repo, python, '-B', service, '--debug-browser', '--builds', builds, env=env, foreground_service=True)
    else:
        raise ValueError(f'Unknown development command: {argv}')
    return 0


if __name__ == '__main__':
    if len(sys.argv) != 4 or sys.argv[1] not in ('--assemble', '--stage-app'):
        raise SystemExit('Use ./Cinter build dev or the Xcode project')
    if sys.argv[1] == '--stage-app':
        finalize_development_app(Path(sys.argv[2]), Path(sys.argv[3]))
    else:
        assemble(Path(__file__).resolve().parents[2], Path(sys.argv[2]), Path(sys.argv[3]))

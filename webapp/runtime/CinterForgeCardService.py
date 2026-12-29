"""Own the Server Card process on behalf of Terminal's private PythonHost RPC.

The native owner supplies the installed interpreter and entrypoint; this module
never provisions an environment, probes a source checkout or exposes a token to
WebView code. One pipe owns one child for its entire lifetime.
"""
from __future__ import annotations

from collections import deque
from concurrent.futures import Future, TimeoutError
from contextlib import contextmanager
from http.client import HTTPConnection
import os
from pathlib import Path
import secrets
import select
import time
import subprocess
import sys
import threading


@contextmanager
def developer_stage_lock(builds: Path, *, exclusive: bool):
    """Serialize developer CardService use and replacement; never unlink the lock."""
    import fcntl
    path = builds / 'Intermediates/CinterForgeTerminal/Dev/runtime-stage.lock'
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('a+b') as stream:
        try:
            fcntl.flock(stream.fileno(), (fcntl.LOCK_EX if exclusive else fcntl.LOCK_SH) | fcntl.LOCK_NB)
        except BlockingIOError as error:
            message = ('Quit CinterForge Terminal and stop debug dev before rebuilding its runtime'
                       if exclusive else 'Development runtime is being built; launch Terminal after Build completes')
            raise RuntimeError(message + f' ({path})') from error
        # Close only, never explicitly unlock: the Card service child may
        # inherit this open file description and must retain its lifetime lock.
        yield stream.fileno()


class CinterForgeCardService:
    PORT = 20380

    def __init__(self, command, *, cwd, env, port=PORT, startup_timeout=60, log=None, pass_fds=()):
        self._token = secrets.token_urlsafe(36)
        self.origin = f'http://127.0.0.1:{port}/'
        self._port = port
        self._ready = Future()
        self._lock = threading.Lock()
        self._init_http_pool()
        self._log = log
        self._startup_output = deque(maxlen=12)
        inherited = {'pass_fds': pass_fds} if pass_fds else {}
        self._process = subprocess.Popen(
            command, cwd=cwd, env=env, stdin=subprocess.PIPE,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
            encoding='utf-8', errors='replace', bufsize=1, **inherited,
        )
        self._reader = threading.Thread(target=self._read_output,
                                        name='cinter-card-service-output', daemon=True)
        self._reader.start()
        try:
            self._process.stdin.write(self._token + '\n')
            self._process.stdin.flush()
            self._ready.result(timeout=startup_timeout)
            self.check_running()
        except BaseException as error:
            try:
                self.stop()
            except Exception as cleanup_error:
                print(f'[Card service] startup cleanup: {cleanup_error}', file=sys.stderr, flush=True)
            if isinstance(error, TimeoutError):
                raise RuntimeError('CinterCore did not report readiness before startup deadline'
                                   + self._startup_diagnostics()) from error
            raise

    @classmethod
    def launch(cls, builds: Path, interpreter: str, entrypoint: str, storage: Path, *, log=None):
        """Accept only explicitly selected, staged resources under immutable Builds."""
        root = builds.resolve(strict=True)

        def staged_file(relative):
            path = Path(relative)
            if path.is_absolute() or '..' in path.parts or not path.parts:
                raise ValueError('Card service input must be a Builds-relative path')
            resolved = (root / path).resolve(strict=True)
            if not resolved.is_relative_to(root) or not resolved.is_file():
                raise ValueError(f'Card service input is outside staged resources: {relative}')
            return root / path

        python = staged_file(interpreter)
        script = staged_file(entrypoint)
        if script.name != 'CinterCore.py':
            raise ValueError('Card service requires the Server-owned CinterCore.py entrypoint')
        if not os.access(python, os.X_OK):
            raise PermissionError(f'Card service interpreter is not executable: {python}')
        storage = storage.resolve(strict=True)
        if not storage.is_dir():
            raise ValueError('Card service requires an existing writable storage directory')
        env = os.environ.copy()
        # Do not inherit the embedded Terminal Python environment or import paths.
        for name in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
            env.pop(name, None)
        env['PYTHONDONTWRITEBYTECODE'] = '1'
        env['PYTHONNOUSERSITE'] = '1'
        from runtime.CinterForgeDesktop import desktop_site
        site = desktop_site(root)
        if not (site / 'index.html').is_file():
            raise FileNotFoundError(f'Missing installed WebApp: {site}')
        from runtime.CinterForgePaths import application_root
        user_root = application_root(create=True)
        product_root = storage if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer' else user_root
        env['CINTERFORGE_ROOT'] = str(user_root)
        env['CINTERFORGE_BUILD_MODE'] = ('Debug' if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer' else 'Release')
        env['CINTERFORGE_STORAGE_ROOT'] = str(product_root)
        env['CINTERFORGE_INSTALL_STORAGE_ROOT'] = str(product_root)
        env['CINTERFORGE_DESKTOP_APP_ROOT'] = str(root)
        env['CINTERFORGE_DESKTOP_SITE_ROOT'] = str(site)
        from runtime.CinterForgeOfflineCatalog import select as select_catalog
        # The child verifies the signed inventory at the point of ingestion.
        env['CINTERFORGE_DESKTOP_CATALOG_ROOT'] = str(select_catalog(script.parent.parent, user_root))
        env['CINTERFORGE_DESKTOP_USER_DATA_ROOT'] = str(user_root)
        # Exact existing CraftMaster package boundary; verify its receipt only
        # on an Identifire operation, never block Terminal startup.
        system = {'darwin': 'mac', 'linux': 'linux', 'win32': 'win'}[sys.platform]
        package = (storage / 'Applications/CinterForgeCraftMaster/Stage' / system
                   if env['CINTERFORGE_BUILD_MODE'] == 'Debug' else root / 'CinterForgeCraftMaster' / system)
        env['CINTERFORGE_DESKTOP_CRAFTMASTER_PACKAGE'] = str(package)
        command = [str(python), '-B', '-u', str(script), '--native-session',
                   '--http_server', str(cls.PORT)]
        if os.name != 'nt' and env['CINTERFORGE_BUILD_MODE'] == 'Debug':
            with developer_stage_lock(storage, exclusive=False) as descriptor:
                return cls(command, cwd=storage, env=env, startup_timeout=900,
                           log=log, pass_fds=(descriptor,))
        return cls(command, cwd=storage, env=env, startup_timeout=900, log=log)

    def _startup_diagnostics(self):
        lines = list(self._startup_output)
        return '\n' + '\n'.join(lines) if lines else ''

    def _read_output(self):
        try:
            for line in self._process.stdout:
                line = line.rstrip('\r\n')
                if line.startswith('CINTER_NATIVE_READY '):
                    if not self._ready.done():
                        if line == 'CINTER_NATIVE_READY ' + self.origin:
                            self._ready.set_result(None)
                        else:
                            self._ready.set_exception(RuntimeError('Invalid CinterCore readiness address'))
                    else:
                        print('[Card service] unexpected repeated readiness', file=sys.stderr, flush=True)
                else:
                    message = '[Card service] ' + line.replace(self._token, '[redacted]')
                    if not self._ready.done():
                        self._startup_output.append(message[:2000])
                    if self._log is not None:
                        self._log(message)
                    else:
                        print(message, file=sys.stderr, flush=True)
            if not self._ready.done():
                self._ready.set_exception(RuntimeError(
                    f'CinterCore exited before readiness (exit {self._process.wait()})'
                    + self._startup_diagnostics()))
        except Exception as error:
            if not self._ready.done():
                self._ready.set_exception(error)
            else:
                print(f'[Card service] output reader failed: {error}', file=sys.stderr, flush=True)

    def check_running(self):
        code = self._process.poll()
        if code is not None:
            raise RuntimeError(f'CinterCore exited unexpectedly (exit {code})')

    def _init_http_pool(self):
        self._http_slots = threading.BoundedSemaphore(8)
        self._http_lock = threading.Lock()
        self._http_idle = deque()
        self._http_stopped = False

    def _close_http_pool(self):
        with self._http_lock:
            self._http_stopped = True
            while self._http_idle:
                self._http_idle.pop()[0].close()

    def request(self, method, path, *, body=None, content_type=None, accept=None):
        """Private server-to-server transport; never accept browser authorization.

        A future browser route must independently authorize the caller and
        constrain its operation before invoking this transport. Redirects are
        returned, not followed; credentials never leave the fixed loopback port.
        """
        with self.open_response(method, path, body=body, content_type=content_type, accept=accept) as response:
            return response.status, response.getheader('Content-Type'), response.read()

    @contextmanager
    def open_response(self, method, path, *, body=None, content_type=None, accept=None, range_header=None, if_range=None, timeout=30):
        """Own the authenticated upstream connection until the consumer finishes."""
        if method not in ('GET', 'HEAD', 'POST', 'PUT', 'DELETE'):
            raise ValueError('Unsupported Card service request method')
        if (not path.startswith('/') or path.startswith('//') or '\\' in path
                or any(ord(character) < 32 for character in path)):
            raise ValueError('Card service requires a local request path')
        self.check_running()
        headers = {'X-CPH-Token': self._token}
        if content_type is not None:
            headers['Content-Type'] = content_type
        if accept is not None:
            headers['Accept'] = accept
        if method == 'GET':
            if range_header is not None:
                headers['Range'] = range_header
            if if_range is not None:
                headers['If-Range'] = if_range
        if not self._http_slots.acquire(timeout=timeout):
            raise TimeoutError('Card service connection pool is busy')
        connection = None
        reusable = False
        try:
            with self._http_lock:
                if self._http_stopped:
                    raise RuntimeError('Card service transport is stopping')
                while self._http_idle:
                    candidate, parked = self._http_idle.pop()
                    # Discard an expired/closed idle socket before sending any
                    # bytes. There is no retry of a failed request.
                    if (candidate.sock is not None and time.monotonic() - parked < 15
                            and not select.select([candidate.sock], [], [], 0)[0]):
                        connection = candidate
                        break
                    candidate.close()
                if connection is None:
                    connection = HTTPConnection('127.0.0.1', self._port, timeout=timeout)
            connection.timeout = timeout
            if connection.sock is not None:
                connection.sock.settimeout(timeout)
            connection.request(method, path, body=body, headers=headers)
            response = connection.getresponse()
            try:
                yield response
                reusable = response.isclosed() and not response.will_close and connection.sock is not None
            finally:
                response.close()
        finally:
            if connection is not None:
                with self._http_lock:
                    if reusable and not self._http_stopped:
                        self._http_idle.append((connection, time.monotonic()))
                    else:
                        connection.close()
            self._http_slots.release()

    def stop(self):
        """Close the owner pipe; reap only our child, reporting any shutdown failure."""
        with self._lock:
            self._close_http_pool()
            if not self._process.stdin.closed:
                try:
                    self._process.stdin.close()
                except BrokenPipeError:
                    pass  # The child's actual exit status is checked below.
            try:
                code = self._process.wait(timeout=10)
            except subprocess.TimeoutExpired as error:
                self._process.kill()
                self._process.wait()
                raise RuntimeError('CinterCore failed to stop after owner pipe closed') from error
            finally:
                self._reader.join(timeout=2)
                if self._reader.is_alive():
                    # A descendant retaining the output pipe must not block
                    # owner shutdown on a cross-thread buffered stream close.
                    raise RuntimeError('CinterCore output pipe did not close after child exit')
                self._process.stdout.close()
            if code:
                raise RuntimeError(f'CinterCore stopped with exit {code}')

"""Native development transport for the existing Server UCReg LocalAPI.

No account database, auth implementation, HTML or entitlement ledger lives here.
Production hosted authentication is intentionally not enabled by this adapter.
"""
from concurrent.futures import Future, TimeoutError
from http.client import HTTPConnection, HTTPException
from http.cookies import SimpleCookie, CookieError
import os
from pathlib import Path
import re
import secrets
import subprocess
import threading
from urllib.parse import urlsplit

PORT = 20350
COOKIE = 'cinterforge_ucreg_session'
ROUTES = {
    '/api/me.php': 'GET', '/api/v1/accounts/me': 'GET',
    '/api/login.php': 'POST', '/api/logout.php': 'POST',
    '/api/manage_users.php': 'POST', '/api/v1/admin/licenses': 'POST',
    '/api/v1/auth/providers': 'GET', '/api/v1/auth/password': 'POST',
    '/api/v1/admin/recovery': 'POST',
}


class LocalAccountOwner:
    def __init__(self, builds):
        builds = Path(builds).resolve(strict=True)
        hosted = builds / 'Applications/UCReg/Hosted'
        database = hosted / 'Data/ucreg.sqlite3'
        python = hosted / 'Environment' / ('Scripts/python.exe' if os.name == 'nt' else 'bin/python')
        source = builds.parent / 'CinterForgeServer'
        if not database.is_file() or not python.is_file() or not (source / 'cf/hosted/ucreg.py').is_file():
            raise RuntimeError('Existing local UCReg account service is not set up. Use the existing WebApp local setup; do not create a second database.')
        self.grant = secrets.token_urlsafe(48)
        self.port = PORT
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE='1')
        for key in ('PYTHONHOME', 'PYTHONPATH', 'VIRTUAL_ENV'):
            env.pop(key, None)
        self.process = subprocess.Popen([str(python), '-B', '-m', 'cf.hosted.ucreg', 'serve-native',
                                         '--database', str(database), '--port', str(self.port)], cwd=source, env=env,
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            self.process.stdin.write((self.grant + '\n').encode())
            self.process.stdin.flush()
            ready = Future()
            def read():
                try:
                    ready.set_result(self.process.stdout.readline())
                except OSError as exc:
                    ready.set_exception(exc)
            threading.Thread(target=read, daemon=True).start()
            if ready.result(timeout=10) != b'CINTER_ACCOUNT_READY\n':
                raise RuntimeError('Local account service could not start; check port 20350 and the managed account environment.')
        except BaseException:
            self.stop()
            raise

    def stop(self):
        if self.process.stdin and not self.process.stdin.closed:
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
        try:
            self.process.wait(timeout=4)
        except subprocess.TimeoutExpired:
            self.process.terminate()
            try:
                self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
        if self.process.stdout:
            self.process.stdout.close()

    def request(self, method, path, body, headers):
        conn = HTTPConnection('127.0.0.1', self.port, timeout=15)
        try:
            conn.request(method, path, body=body, headers={**headers, 'X-Cinter-Account-Owner': self.grant})
            response = conn.getresponse()
            payload = response.read(2 * 1024 * 1024 + 1)
            if len(payload) > 2 * 1024 * 1024:
                raise RuntimeError('Account response too large')
            return response.status, payload, response.getheader('Set-Cookie')
        finally:
            conn.close()


def serve_account(handler, method):
    route = urlsplit(handler.path)
    if route.path not in ROUTES:
        return False
    from runtime.CinterForgeDesktop import native_request
    if not native_request(handler) or (method == 'POST' and handler.headers.get('Origin') != 'http://' + handler.headers.get('Host', '')):
        handler._json(403, {'error':'Authenticated native account access required'})
        return True
    if route.query or ROUTES[route.path] != method:
        handler._json(405, {'error':'Unsupported account request'})
        return True
    owner = handler.server
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') != 'developer' or owner.mutable_builds.name != 'Builds':
        handler._json(503, {'error':'Production account transport is not configured. Local development only.'})
        return True
    try:
        headers = {}
        body = None
        if method == 'POST':
            length = int(handler.headers.get('Content-Length', '0'))
            if not 0 < length <= 1024*1024 or handler.headers.get('Transfer-Encoding') or handler.headers.get('Content-Type','').split(';')[0] != 'application/json':
                handler._json(400, {'error':'Invalid account request body'})
                return True
            body = handler.rfile.read(length)
            headers['Content-Type'] = 'application/json'
            csrf = handler.headers.get('X-CSRF-Token', '')
            if csrf:
                headers['X-CSRF-Token'] = csrf
        status, payload, cookie = account_request(handler, method, route.path, body, headers)
    except (OSError, ValueError, RuntimeError, TimeoutError, HTTPException, CookieError):
        handler._json(503, {'error':'Local UCReg account service unavailable. Check the existing local account environment and port 20350.'})
        return True
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Content-Length', str(len(payload)))
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('X-Content-Type-Options', 'nosniff')
    if cookie:
        parsed = SimpleCookie(cookie)
        if COOKIE in parsed and '\r' not in cookie and '\n' not in cookie:
            handler.send_header('Set-Cookie', parsed[COOKIE].OutputString())
    handler.end_headers()
    handler.wfile.write(payload)
    return True


def account_request(handler, method, path, body, headers):
    """Forward only the authenticated account cookie to the private owner."""
    owner = handler.server
    cookies = SimpleCookie(handler.headers.get('Cookie',''))
    if COOKIE in cookies and re.fullmatch('[0-9a-f]{64}', cookies[COOKIE].value):
        headers['Cookie'] = COOKIE + '=' + cookies[COOKIE].value
    with owner.account_service_lock:
        if getattr(owner, '_stopping', False):
            raise RuntimeError('Terminal is shutting down')
        if owner.account_service is not None and owner.account_service.process.poll() is not None:
            owner.account_service.stop()
            owner.account_service = None
        if owner.account_service is None:
            owner.account_service = LocalAccountOwner(owner.mutable_builds)
        return owner.account_service.request(method, path, body, headers)


def account_rights(handler):
    """Resolve the current native account on each protected request; fail closed."""
    from runtime.CinterForgeDesktop import native_request
    if (os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') != 'developer' or
            not native_request(handler)):
        return ()
    try:
        status, body, _ = account_request(handler, 'GET', '/api/me.php', None, {})
        if status == 200:
            import json
            result = json.loads(body)
            if isinstance(result.get('entitlements'), list):
                return tuple(result['entitlements'])
    except (OSError, ValueError, RuntimeError, TimeoutError, HTTPException, CookieError):
        pass
    return ()

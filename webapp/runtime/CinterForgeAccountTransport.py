"""Native development transport for the single Server UCReg account authority.

No account database, auth implementation, HTML or entitlement ledger lives here.
Production hosted authentication is intentionally not enabled by this adapter.
"""
from concurrent.futures import Future, TimeoutError
from http.client import HTTPConnection, HTTPException
from http.cookies import SimpleCookie, CookieError
import os
import json
from pathlib import Path
import re
import subprocess
import threading
import webbrowser
from urllib.parse import parse_qs, urlsplit

PORT = 20350
COOKIE = 'cinterforge_ucreg_session'
ROUTES = {
    '/api/v1/accounts/me': 'GET',
    '/api/v1/accounts/identities/unlink': 'POST',
    '/api/v1/auth/login': 'POST', '/api/v1/auth/logout': 'POST',
    '/api/v1/admin/users': 'POST', '/api/v1/admin/licenses': 'POST',
    '/api/v1/auth/providers': 'GET', '/api/v1/auth/password': 'POST',
    '/api/v1/auth/start': 'POST', '/api/v1/auth/native/claim': 'POST',
    '/api/v1/admin/recovery': 'POST',
}


class LocalAccountOwner:
    """The existing managed RuntimeEnv launches or attaches to Server workerd.

    The native host remains the full Terminal application. This child owns only
    account-service lifetime and the private loopback authorization grant.
    """
    def __init__(self, builds):
        builds = Path(builds).resolve(strict=True)
        from runtime.CinterForgeDevTools import _server_environment_root, runtime_python_environment
        runtime = _server_environment_root(builds)
        python = runtime / ('python/python.exe' if os.name == 'nt' else 'python/bin/cinter-python')
        source = builds.parent / 'CinterForgeServer'
        if not python.is_file() or not (source / 'cf/hosted/cloudflare_runtime.py').is_file():
            raise RuntimeError('Local UCReg runtime is not prepared. Run the ordinary Terminal development build.')
        self.port = PORT
        self.process = subprocess.Popen([str(python), '-B', '-E', '-s', '-m', 'cf.hosted.cloudflare_runtime',
                                         'serve-local', str(builds)], cwd=source, env=runtime_python_environment(),
                                        stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        try:
            ready = Future()
            def read():
                try:
                    ready.set_result(self.process.stdout.readline())
                except OSError as exc:
                    ready.set_exception(exc)
            threading.Thread(target=read, daemon=True).start()
            line = ready.result(timeout=180)
            if not line:
                raise RuntimeError('Local UCReg account service could not start; see Server diagnostics.')
            value = json.loads(line)
            if value.get('port') != self.port or not re.fullmatch('[0-9a-f]{64}', value.get('token', '')):
                raise RuntimeError('Invalid local UCReg owner readiness response')
            self.grant = value['token']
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
            self.process.wait(timeout=20)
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
        conn = HTTPConnection('127.0.0.1', self.port, timeout=120)
        try:
            conn.request(method, path, body=body, headers={**headers, 'X-Cinter-Probe': self.grant})
            with conn.getresponse() as response:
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
        federation = route.path in ('/api/v1/auth/providers','/api/v1/auth/start','/api/v1/auth/native/claim')
        if federation:
            # CardService already owns the registered localhost:20380 browser
            # callback. Never open a new service or navigate the native WebView.
            if route.path == '/api/v1/auth/start':
                service = getattr(owner,'card_service',None)
                if service is None:
                    handler._json(503, {'error':'Local Card service is not ready for browser sign-in'})
                    return True
                service.check_running()
            headers['X-Cinter-Native-Federation'] = 'client'
        status, payload, cookie = account_request(handler, method, route.path, body, headers)
        if status == 200 and route.path == '/api/v1/accounts/me':
            try:
                snapshot = json.loads(payload)
                identities = [identity for identity in snapshot.get('connected_identities', [])
                              if isinstance(identity, dict) and identity.get('provider') == 'steam'
                              and not identity.get('name') and isinstance(identity.get('reference'), str)
                              and re.fullmatch(r'[0-9]{17}', identity['reference'])]
                subjects = list(dict.fromkeys(identity['reference'] for identity in identities))
                service = getattr(owner, 'card_service', None)
                if subjects and service is not None:
                    # The native host cannot import the isolated Server runtime.
                    # Reuse the existing authenticated CardService connection.
                    profiles = {}
                    for offset in range(0, len(subjects), 32):
                        requested = subjects[offset:offset+32]
                        code, _, data = service.request('POST', '/api/v1/native/steam/profiles',
                            body=json.dumps({'subjects': requested}).encode('utf-8'),
                            content_type='application/json', accept='application/json')
                        if code != 200:
                            raise RuntimeError('Steam profile resolver returned HTTP ' + str(code))
                        result = json.loads(data)['profiles']
                        if not isinstance(result, dict):
                            raise ValueError('Invalid Steam profile response')
                        for subject in requested:
                            profile = result.get(subject)
                            if not isinstance(profile, dict):
                                continue
                            if (isinstance(profile.get('name'), str) and profile['name']
                                    and profile.get('name_source') in ('local_steam_client', 'steam_web_api')):
                                profiles[subject] = {'name': profile['name'], 'name_source': profile['name_source']}
                            elif profile.get('name_status') in ('not_configured', 'credentials_rejected', 'not_returned', 'unavailable'):
                                profiles[subject] = {'name_status': profile['name_status']}
                    for identity in identities:
                        profile = profiles.get(identity['reference'])
                        if profile:
                            identity.update(profile)
                    if profiles:
                        payload = json.dumps(snapshot, ensure_ascii=False).encode('utf-8')
            except (OSError, RuntimeError, ValueError, TypeError, KeyError, HTTPException, TimeoutError) as exc:
                # Optional presentation metadata must not break the verified session.
                handler.log_message('WARN: Optional Steam profile lookup unavailable: %s', type(exc).__name__)
        if route.path == '/api/v1/auth/start' and status == 200:
            result = json.loads(payload)
            launch = urlsplit(result['url'])
            ticket = parse_qs(launch.query)
            if (launch.scheme != 'http' or launch.netloc != 'localhost:20380'
                    or launch.path != '/api/v1/auth/native/launch' or launch.fragment
                    or set(ticket) != {'ticket'} or len(ticket['ticket']) != 1
                    or not re.fullmatch('[A-Za-z0-9_-]{64}',ticket['ticket'][0])
                    or not re.fullmatch('[A-Za-z0-9_-]{64}',result.get('claim',''))):
                raise RuntimeError('Invalid native browser authorization response')
            if not webbrowser.open(result['url'], new=2):
                handler._json(503, {'error':'Could not open the external browser for sign-in'})
                return True
            # Only the native WebView receives the claim, not the browser URL.
            payload = json.dumps({'success':True,'claim':result['claim']}).encode()
    except (OSError, ValueError, RuntimeError, TimeoutError, HTTPException, CookieError, KeyError, TypeError, webbrowser.Error):
        handler._json(503, {'error':'Local UCReg account service unavailable. Check the Server UCReg service.'})
        return True
    handler.send_response(status)
    handler.send_header('Content-Type', 'application/json; charset=utf-8')
    handler.send_header('Content-Length', str(len(payload)))
    handler.send_header('Cache-Control', 'no-store')
    handler.send_header('X-Content-Type-Options', 'nosniff')
    if cookie:
        parsed = SimpleCookie(cookie)
        if COOKIE in parsed and '\r' not in cookie and '\n' not in cookie:
            parsed[COOKIE]['samesite'] = 'Strict'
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
        try:
            return owner.account_service.request(method, path, body, headers)
        except (OSError, HTTPException):
            # Never replay a possibly committed write. A subsequent user
            # request can reacquire the same persistent authority.
            owner.account_service.stop()
            owner.account_service = None
            raise


def account_rights(handler):
    """Resolve the current native account on each protected request; fail closed."""
    from runtime.CinterForgeDesktop import native_request
    if (os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') != 'developer' or
            not native_request(handler)):
        return ()
    try:
        status, body, _ = account_request(handler, 'GET', '/api/v1/accounts/me', None, {})
        if status == 200:
            import json
            result = json.loads(body)
            if isinstance(result.get('entitlements'), list):
                return tuple(result['entitlements'])
    except (OSError, ValueError, RuntimeError, TimeoutError, HTTPException, CookieError):
        pass
    return ()

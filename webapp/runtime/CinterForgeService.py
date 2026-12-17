"""CinterForgeService — CinterForge Terminal application runtime.

PURPOSE: PythonHost start/stop RPC, owning native-PID listener supervision, and standalone HTTP bootstrap.
METHODS: _watch_native_http_parent, handle, bootstrap_smoke_main
STARTUP: Loaded by CinterForgeTerminal.py, the sole staged service entry.
SHUTDOWN: The native owner supervises runtime shutdown. Never execute Setup.
DEPENDENCIES: Standard library and directly imported runtime owners; no host/lifecycle imports.
All function bodies and HTTP/CLI interfaces are retained from the Phase 4 source.
"""
from __future__ import annotations
import base64
import hashlib
import ctypes
from collections import deque
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import importlib.util
import ipaddress
import json
import mimetypes
import os
from pathlib import Path
import platform
import re
import secrets
import select
import shlex
import shutil
import signal
import socket
import stat
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import uuid
from typing import Callable
from urllib.parse import unquote, urlsplit, parse_qs, urlparse
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError
import zipfile
if os.name != 'nt':
    import fcntl
    import pty
    import select
    import struct
    import termios
from runtime.CinterForgeVM import CinterForgeVM
from runtime.CinterForgeLogging import CinterForgeRuntimeLog
from runtime.CinterForgeCode import CinterForgeCodeWorkspace
from runtime.CinterForgeGuest import CinterForgeGuestSupervisor



_server = None


_server_thread = None


_guest_boot_cancel = threading.Event()


# Capture the direct native parent before a listener can be bound. The worker
# may receive several stop/start RPCs during a server reboot; ownership belongs
# to the worker, not to a particular server instance.
_native_parent_pid = os.getppid()
_native_watch_lock = threading.Lock()
_native_watch_started = False


def _start_native_http_watch() -> None:
    """Arm process-lifetime supervision before creating any listening socket."""
    global _native_watch_started
    with _native_watch_lock:
        if _native_watch_started:
            return
        parent_pid = _native_parent_pid
        if parent_pid <= 1 or os.getppid() != parent_pid:
            raise RuntimeError('Native HTTP owner has already exited')
        parent_handle = None
        if os.name == 'nt':
            # On Windows getppid() continues to return the original PID after
            # death. Keep a real kernel process handle, not a PID liveness guess.
            kernel = ctypes.WinDLL('kernel32', use_last_error=True)
            kernel.OpenProcess.argtypes = [ctypes.c_uint32, ctypes.c_int, ctypes.c_uint32]
            kernel.OpenProcess.restype = ctypes.c_void_p
            kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
            kernel.WaitForSingleObject.restype = ctypes.c_uint32
            kernel.CloseHandle.argtypes = [ctypes.c_void_p]
            kernel.CloseHandle.restype = ctypes.c_int
            parent_handle = kernel.OpenProcess(0x00100000, 0, parent_pid)  # SYNCHRONIZE
            if not parent_handle:
                raise RuntimeError('Cannot verify native HTTP owner process')
            if kernel.WaitForSingleObject(parent_handle, 0) != 0x102:  # WAIT_TIMEOUT
                kernel.CloseHandle(parent_handle)
                raise RuntimeError('Native HTTP owner has already exited')
        threading.Thread(target=_watch_native_http_parent,
                         args=(parent_pid, parent_handle),
                         name='cinter-native-http-owner', daemon=True).start()
        _native_watch_started = True


def _watch_native_http_parent(parent_pid: int, parent_handle=None) -> None:
    """On owner death, release every socket even if ordinary cleanup hangs.

    Only this worker is terminated. The existing independent VM watchdog owns
    guest cleanup; never terminate a foreign listener or another native owner.
    The bounded cleanup runs on a different thread so a stuck lock or log flush
    cannot keep the HTTP process alive. OS process exit closes all its sockets.
    """
    if parent_handle is not None:
        kernel = ctypes.WinDLL('kernel32', use_last_error=True)
        kernel.WaitForSingleObject.argtypes = [ctypes.c_void_p, ctypes.c_uint32]
        kernel.WaitForSingleObject.restype = ctypes.c_uint32
        kernel.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel.CloseHandle.restype = ctypes.c_int
        try:
            kernel.WaitForSingleObject(parent_handle, 0xffffffff)
        finally:
            kernel.CloseHandle(parent_handle)
    else:
        while os.getppid() == parent_pid:
            time.sleep(0.1)
    try:
        print("PythonHost native owner exited; stopping orphaned worker", file=sys.stderr, flush=True)
    except OSError:
        pass  # Diagnostics must never interfere with orphan cleanup.
    server = _server
    if server is not None:
        def cleanup():
            try:
                server.stop()
            except Exception:
                pass
        closing = threading.Thread(target=cleanup, name='cinter-orphan-cleanup', daemon=True)
        closing.start()
        closing.join(timeout=2.0)
    # Also covers crashes during startup, attach, and an in-flight stop RPC.
    os._exit(0)


def handle(method: str, params: dict) -> dict:
    """Invoked through the already-shipped PythonHost service RPC worker."""
    from runtime import CinterForgeAuthentication as _CinterForgeAuthentication
    from runtime import CinterForgeHTTP as _CinterForgeHTTP
    from runtime import CinterForgeSessions as _CinterForgeSessions
    from runtime import CinterForgeSettings as _CinterForgeSettings
    from runtime import CinterForgeVMOperations as _CinterForgeVMOperations
    global _server, _server_thread
    if method == 'start':
        if _server is not None:
            raise RuntimeError('CinterForgeTerminal HTTP server already started')
        _start_native_http_watch()
        _guest_boot_cancel.clear()
        builds = Path(params['builds']).resolve(strict=True)
        if builds.name != 'Builds' or not _CinterForgeSettings.ASSETS.is_relative_to(builds):
            raise ValueError('Shell resources must be staged inside the shared Builds directory')
        # Opening a second native window should reuse the running local Host,
        # rather than trying to bind a second listener to the reserved port.
        guest_http = os.environ.get('CINTER_GUEST_APP_HTTP') == '1'
        browser_debug = params.get('browser_debug') is True
        if browser_debug and (guest_http or os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') != 'developer'):
            raise ValueError('Browser debug requires explicit local development mode')
        existing = None if guest_http or browser_debug else _CinterForgeAuthentication._existing_lan_owner(builds)
        if existing is not None:
            return {'url': f'http://127.0.0.1:{_CinterForgeAuthentication.LAN_HTTP_PORT}/',
                    'native_grant': existing['native_grant'], 'attached': True}
        try:
            _server = (_CinterForgeHTTP.CinterForgeHTTPServer(builds, browser_debug=True)
                       if browser_debug else _CinterForgeHTTP.CinterForgeHTTPServer(builds, lan=not guest_http))
        except OSError as error:
            if browser_debug or guest_http or getattr(error, 'errno', None) not in (48, 98, 10048):
                raise
            # On abrupt native/Xcode exit a previous worker can survive past
            # the old four-second grace period. Ask only an authenticated,
            # orphaned CinterForge listener to stop itself, then wait for bind.
            # A foreign listener is never killed or re-used.
            recovery_requested = _CinterForgeAuthentication._request_orphaned_lan_shutdown(builds)
            for _ in range(60):
                time.sleep(0.25)
                if not recovery_requested:
                    recovery_requested = _CinterForgeAuthentication._request_orphaned_lan_shutdown(builds)
                existing = _CinterForgeAuthentication._existing_lan_owner(builds)
                if existing is not None:
                    return {'url': f'http://127.0.0.1:{_CinterForgeAuthentication.LAN_HTTP_PORT}/',
                            'native_grant': existing['native_grant'], 'attached': True}
                try:
                    _server = _CinterForgeHTTP.CinterForgeHTTPServer(builds, lan=not guest_http)
                    break
                except OSError as again:
                    if getattr(again, 'errno', None) not in (48, 98, 10048):
                        raise
            else:
                raise RuntimeError('HTTP port 20300 is occupied by an unverified listener; '
                                   'no other process was terminated') from error
        try:
            # Startup is app-owned, not PTY-owned. Installed DevTools (or a
            # newly staged bundle) boots one VM and two persistent guests.
            writable = _server.mutable_builds
            os.environ['CINTER_TERMINAL_WRITABLE_ROOT'] = str(writable)
            if writable.name == 'Builds':
                os.environ['CINTER_BUILDS_ROOT'] = str(writable)
                os.environ['CINTER_TERMINAL_RUNTIME_MODE'] = 'developer'
                # Xcode's native service worker starts before any PTY. Resolve
                # the same real Steam library that a later shell would use,
                # otherwise sdk_root() may report no DevTools until a tab opens.
                # Do not invent a default path or create a library here.
                steam = _CinterForgeSessions._installed_application_root(builds)
                if steam is not None:
                    os.environ['CINTERFORGE_ROOT'] = str(steam)
            else:
                # A downloaded signed app is installed-mode even on machines
                # with no Steam client or library. DevTools remain optional.
                os.environ['CINTER_TERMINAL_RUNTIME_MODE'] = 'installed'
                steam = _CinterForgeSessions._installed_application_root(builds)
                if steam is not None:
                    os.environ['CINTERFORGE_ROOT'] = str(steam)
            os.environ['CINTER_CODE_WORKSPACE'] = str(Path(_server.code_workspace.details()['cwd']))
            if browser_debug or (not guest_http and os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'installed'):
                from runtime.CinterForgeDesktop import card_service_launch_contract
                from runtime.CinterForgeCardService import CinterForgeCardService
                from runtime.CinterForgePaths import repair_application_from_bundle
                interpreter, entrypoint = card_service_launch_contract(_server)
                _server.card_service = CinterForgeCardService.launch(
                    builds, interpreter, entrypoint, writable, log=_server.log_event)
                if not browser_debug:
                    repair_application_from_bundle(builds, log=_server.log_event)
            if not guest_http:
                from runtime.CinterForgeWebSockets import CinterForgeSidecarPorts
                _server.sidecars = CinterForgeSidecarPorts(_server)
                _server.sidecars.start()
                if not browser_debug:
                    _CinterForgeAuthentication._write_lan_owner(_server)
            _server_thread = threading.Thread(target=_server.serve_forever, name='cinter-http', daemon=True)
            _server_thread.start()
            # DevTools are optional: merely opening the Terminal never boots
            # Colima, Docker, Linux/Windows guests, or their VNC endpoints.
            # One explicit guest-boot request owns the same existing supervisor.
        except Exception:
            _server.stop()
            _server = None
            raise
        return {'url': _server.origin + '/', 'port': _server.server_port,
                'native_grant': _server.native_grant,
                'platform': _server.system, 'server_log': str(_server.log.path)}
    if method == 'start_card_service':
        # This is private native PythonHost RPC, never a browser HTTP route.
        # The native composition owner must supply the real staged artifact paths.
        owner = _server
        if owner is None or owner._stopping:
            raise RuntimeError('Terminal must own a running HTTP service first')
        from runtime.CinterForgeCardService import CinterForgeCardService
        with owner.card_service_lock:
            if owner._stopping:
                raise RuntimeError('Terminal is stopping')
            if owner.card_service is not None:
                owner.card_service.check_running()
                return {'ready': True, 'port': CinterForgeCardService.PORT}
            owner.card_service = CinterForgeCardService.launch(
                owner.builds, params['interpreter'], params['entrypoint'],
                owner.mutable_builds, log=owner.log_event)
        return {'ready': True, 'port': CinterForgeCardService.PORT}
    if method == 'service_health':
        # The native app must not remain alive with a dead HTTP listener while
        # its Colima watchdog sees the native PID and keeps the guests running.
        alive = (_server is not None and _server_thread is not None and
                 _server_thread.is_alive() and _server._http_serving.is_set() and
                 not _server._stopping)
        if alive and _server.card_service is not None:
            _server.card_service.check_running()
        return {'alive': alive}
    if method == 'next_lifecycle_reboot_request':
        if _server is None:
            return {'requested': False}
        with _server.debug_lock:
            if not _server.lifecycle_actions:
                return {'requested': False}
            action = _server.lifecycle_actions.popleft()
            return {'requested': True, **action}
    if method == 'next_debugger_request':
        if _server is None:
            return {'requested': False}
        with _server.debug_lock:
            if _server.debug_requests:
                _server.debug_requests -= 1
                return {'requested': True}
            return {'requested': False}
    if method == 'shutdown_runtime':
        # Called after HTTP stop by the native application, NOT for server
        # reload. An independent watcher performs the same action on a crash.
        _guest_boot_cancel.set()
        _CinterForgeVMOperations.stop_runtime_vm()
        return {'stopped': True, 'guests': ['linux', 'win'], 'vm': _CinterForgeSettings.PROFILE}
    if method == 'stop':
        closing = _server
        _server = None
        if closing is not None:
            closing.stop()
        return {'stopped': True}
    raise ValueError(f'Unsupported CinterForgeTerminal host method: {method}')


def debug_browser_main(argv: list[str] | None = None) -> int:
    """Run the real local development HTTP owner with the OS browser as client."""
    import argparse
    from urllib.parse import urlencode

    parser = argparse.ArgumentParser(description='CinterForge Terminal browser development')
    parser.add_argument('--builds', required=True, type=Path)
    args = parser.parse_args(argv)
    builds = args.builds.resolve(strict=True)
    if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') != 'developer':
        raise RuntimeError('Use ./Cinter debug dev from the source checkout')
    stopped = threading.Event()
    def request_stop(_signum, _frame):
        stopped.set()
    for signum in (signal.SIGINT, signal.SIGTERM):
        signal.signal(signum, request_stop)
    started = False
    try:
        reply = handle('start', {'builds': str(builds), 'browser_debug': True})
        started = True
        if reply.get('attached'):
            raise RuntimeError('Close the existing Terminal before browser debugging')
        if stopped.is_set():
            return 0
        url = reply['url']
        # Pass the private launcher grant directly to the browser, never log it.
        result = subprocess.run(['/usr/bin/open', url + '_native_open?' +
                                 urlencode({'key': reply['native_grant']})],
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result.returncode:
            raise RuntimeError(f'Cannot open development browser (exit {result.returncode})')
        print(f'[DEV] Browser development service ready: {url} (Ctrl-C to stop)', flush=True)
        while not stopped.wait(0.5):
            if not handle('service_health', {}).get('alive'):
                raise RuntimeError('Development HTTP service stopped unexpectedly')
    finally:
        if started:
            handle('stop', {})
    return 0


def bootstrap_smoke_main(argv: list[str] | None = None) -> int:
    """Launch the *staged* HTTP service using the packaged Python interpreter.

    This entry point is used only by the CinterForgeTerminal Setup smoke. Readiness
    is sent through a private file in Builds, rather than an unauthenticated
    public API or an application log containing the bearer token.
    """
    from runtime import CinterForgeHTTP as _CinterForgeHTTP
    from runtime import CinterForgeSettings as _CinterForgeSettings
    import argparse
    parser = argparse.ArgumentParser(description='CinterForgeTerminal staged HTTP smoke')
    parser.add_argument('--builds', type=Path, required=True)
    parser.add_argument('--ready', type=Path, required=True)
    args = parser.parse_args(argv)
    builds = args.builds.resolve(strict=True)
    ready = args.ready.resolve()
    if builds.name != 'Builds' or not ready.is_relative_to(builds) or ready.parent.is_symlink():
        raise ValueError('Bootstrap smoke must run entirely under sibling Builds')
    if not _CinterForgeSettings.ASSETS.resolve().is_relative_to(builds):
        raise ValueError('Bootstrap smoke requires staged HTML/service under Builds')
    server = _CinterForgeHTTP.CinterForgeHTTPServer(builds)
    stopped = threading.Event()

    def request_stop(_signum, _frame):
        stopped.set()

    for name in ('SIGINT', 'SIGTERM'):
        sig = getattr(signal, name, None)
        if sig is not None:
            signal.signal(sig, request_stop)
    ready.parent.mkdir(parents=True, exist_ok=True)
    with ready.open('x', encoding='utf-8') as stream:
        os.chmod(ready, 0o600) if os.name != 'nt' else None
        json.dump({'schema': 'cinterforge.terminal.http-ready.v1',
                   'origin': server.origin, 'token': server.token,
                   'pid': os.getpid(), 'platform': server.system}, stream)
        stream.flush()
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    try:
        stopped.wait()
    finally:
        server.stop()
        worker.join(timeout=5)
        ready.unlink(missing_ok=True)
    return 0


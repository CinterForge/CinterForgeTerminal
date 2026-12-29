"""CinterForgeHTTP — CinterForge Terminal application runtime.

PURPOSE: Single HTTP server and route handler, authentication and HTTP asset/terminal/guest APIs.
METHODS: CinterForgeHTTPServer, CinterForgeHTTPRequestHandler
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



from runtime.CinterForgeHTTPAuthorization import CinterForgeHTTPAuthorization
from runtime.CinterForgeHTTPCode import CinterForgeHTTPCode
from runtime.CinterForgeHTTPRoutes import CinterForgeHTTPRoutes

from runtime.CinterForgeWebSockets import NumericHTTPServer

class CinterForgeHTTPServer(NumericHTTPServer):
    daemon_threads = True
    # Python 3.11's default TCP accept backlog is only five. The integrated
    # WebView fetches the Hugo shell and many deferred Terminal resources in
    # parallel; macOS can reset queued connections when this backlog fills.
    # Keep enough room for a startup burst, without changing the HTTP routes,
    # authorization or the per-request execution model.
    request_queue_size = 128
    # Unix permits reuse after a closed connection, not a second active listener.
    # Windows SO_REUSEADDR can steal an active port: keep exclusive ownership there.
    allow_reuse_address = os.name != 'nt'

    def __init__(self, builds: Path, *, lan: bool = False, browser_debug: bool = False):
        from runtime import CinterForgeAuthentication as _CinterForgeAuthentication
        from runtime import CinterForgeDiscovery as _CinterForgeDiscovery
        from runtime import CinterForgeGuestShells as _CinterForgeGuestShells
        from runtime import CinterForgeRuntimeBootstrap as _CinterForgeRuntimeBootstrap
        from runtime import CinterForgeService as _CinterForgeService
        from runtime import CinterForgeSessions as _CinterForgeSessions
        from runtime import CinterForgeSettings as _CinterForgeSettings
        from runtime import CinterForgeVMOperations as _CinterForgeVMOperations
        if lan and browser_debug:
            raise ValueError('Browser development service must be loopback-only')
        self.lan = lan
        self.browser_debug = browser_debug
        self.browser_log_lock = threading.Lock()
        self.browser_log_window = 0.0
        self.browser_log_count = 0
        self.lan_id = uuid.uuid4().hex
        self.discovery = None
        self.sidecars = None  # Same owner; HTTP viewer ports + browser WS ports.
        self.card_service = None
        self.account_service = None
        self.account_service_lock = threading.Lock()
        self.java_profile_lock = threading.Lock()
        self.java_profile_observation = None
        self.java_profile_offer = None
        self.card_service_lock = threading.Lock()
        self.converter_service_lock = threading.Lock()
        self.converter_service = None
        self.converter_service_error = None
        self.builds = builds
        self.mutable_builds = _CinterForgeSessions._terminal_mutable_root(builds)
        # The native desktop normally owns the LAN-capable listener. Binding
        # that listener does not make its authenticated local WebView or PTY
        # an installed runtime. Use the same resolved writable root as the
        # service startup (which sets the runtime-mode env after construction).
        # The entitlement endpoint still requires exact loopback and private
        # native/CLI credentials, independently of the listener bind address.
        from runtime.CinterForgeCapabilities import DevelopmentEntitlements
        self.development_entitlements = DevelopmentEntitlements(
            self.mutable_builds.name == 'Builds' and
            os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') != 'installed')
        self.system = _CinterForgeSessions.target_platform()
        documentation = _CinterForgeSettings.ASSETS / 'data/Documentation'
        documentation_pdf = documentation.parent / CinterForgeCodeWorkspace.DOCUMENTATION_PDF
        # A source checkout uses the same authored documentation; installed apps
        # read only the staged copy and never need the source repository.
        if not documentation.is_dir():
            documentation = _CinterForgeSettings.ASSETS.parent / 'docs/Documentation'
            documentation_pdf = self.mutable_builds / 'Intermediates/CinterForgeTerminal/Documentation' / CinterForgeCodeWorkspace.DOCUMENTATION_PDF
            # A source-only developer launch may not have performed Build.
            if not documentation_pdf.is_file():
                documentation_pdf = None
        self.code_workspace = CinterForgeCodeWorkspace(self.mutable_builds, system=self.system,
                                                       documentation=documentation, documentation_pdf=documentation_pdf)
        self.code_sessions = {}  # Code-OSS terminal name -> real host Session or Server Log cursor
        # App-owned Bash PTYs survive Code-OSS tab close/reopen. Exactly one
        # Linux and one Windows process; only this owner may close them.
        self.guest_shells: dict[str, _CinterForgeSessions.CinterForgeTerminalSession] = {}
        self.guest_shells_lock = threading.RLock()
        self.code_sessions_lock = threading.Lock()
        self.code_closed_owners = set()  # Late worker requests cannot revive a closed CodeOSS tab.
        self.lan_login_lock = threading.Lock()
        self.lan_login = _CinterForgeAuthentication._load_lan_login(self.mutable_builds)
        self.lan_cookie = secrets.token_urlsafe(36)
        # Only the local native launcher receives this grant via its private
        # RPC pipe; normal browser pages must use the configured setpass login.
        self.native_grant = secrets.token_urlsafe(48)
        self.native_cookie = secrets.token_urlsafe(48)
        self.cli_token = secrets.token_urlsafe(36)
        log_directory = _CinterForgeSessions._runtime_logs_root(self.mutable_builds)
        self._stopping_lock = threading.Lock()
        self._stopping = False
        self.native_parent_pid = os.getppid()
        self._http_serving = threading.Event()
        # Expose the already-designated Logs tree to the read-only Code-OSS
        # host-file provider; a symlink resolving outside it is still rejected.
        self.code_workspace.host_log_roots = [next(
            (ancestor for ancestor in (log_directory, *log_directory.parents)
             if ancestor.name == 'Logs'), log_directory)]
        self.token = secrets.token_urlsafe(36)
        self.sessions: dict[str, _CinterForgeSessions.CinterForgeTerminalSession] = {}
        self.sessions_lock = threading.Lock()
        self.bedrock_terminal_lock = threading.RLock()
        self.bedrock_terminal_requests = deque()
        # Browser map tabs are read-only views of the existing CraftMaster ZFY cache.
        self.craftmaster_admin_lock = threading.RLock()
        self.craftmaster_admin_process = None
        self.craftmaster_admin_log = None
        self.craftmaster_map_lock = threading.RLock()
        self.craftmaster_map_requests = deque()
        self.craftmaster_maps = {}
        # UI-visible asset reports, viewers and native file selection requests.
        self.asset_actions_lock = threading.RLock()
        self.asset_pack_lock = threading.RLock()  # Persistent selected Minecraft pack.
        self.asset_actions = deque()
        self.asset_upload_lock = threading.RLock()
        self.asset_uploads = {}
        self.devtools_requested = False
        # One app-owned guest initialization, never one per opened terminal tab.
        self.guest_start_lock = threading.Lock()
        self.guest_start_state = 'not-installed'
        self.guest_start_error = ''
        self.guest_ready = []  # Per-platform readiness survives a failed Wine probe.
        self.guest_vnc_ready = []  # Verified VNC endpoint, independent of Bash health.
        self.guest_errors = {}
        # Native app consumes these atomic reboot requests over its existing
        # private JSON-RPC pipe, never through an unauthenticated browser menu.
        self.lifecycle_actions = deque()
        self.debug_requests = 0
        self.lagomorph_requests = 0
        self.macgame_request = None
        # Authoritative per-process game verification state. No fabricated URLs
        # and no persistence until the user explicitly runs `games download`.
        self.game_verification: dict[str, dict] = {}

        self.wargames_requests = 0
        # Ordered shell-to-Code actions: run/reselect versus settings refresh.
        self.code_actions = deque()
        self.html_menus_override = True  # HTML application menu is visible by default on Mac.
        # Never overwrite pending browser story commands with a later click.
        # Each title has one live interpreter tab and one launch generation.
        self.if_actions = deque()
        self.if_active: dict[str, str] = {}
        self.discord_actions = deque()
        self.discord_channels = {}
        self.debug_lock = threading.Lock()
        self.eula_lock = threading.Lock()
        self.eula_requested = False
        # Bedrock is optional. A missing user Steam library must never prevent
        # the WebView, real PTY, Code, debugger or Help from starting.
        self.bedrock = None
        self.bedrock_error = ''
        try:
            self.bedrock = _CinterForgeSessions._load_bedrock_manager()(builds, self.system, user_install=True)
            from runtime.CinterForgeJava import require_stopped_source
            self.bedrock.java_source_guard = lambda world: require_stopped_source(self, world)
        except RuntimeError as exc:
            self.bedrock_error = str(exc)
            print('[CinterForgeTerminal] Bedrock unavailable: ' + self.bedrock_error,
                  file=sys.stderr, flush=True)
        from runtime.CinterForgeJava import story_world_command
        self.code_workspace.story_world_command = lambda action, project, world: story_world_command(self, action, project, world)
        # Bind the reserved port before creating the persistent Server log.
        # Retrying after Xcode Stop must not create a new log file per failed bind.
        address = ('0.0.0.0' if lan else '127.0.0.1',
                   _CinterForgeAuthentication.LAN_HTTP_PORT if lan or browser_debug else 0)
        super().__init__(address, CinterForgeHTTPRequestHandler)
        try:
            self.log = CinterForgeRuntimeLog(log_directory,
                memory_lines=_CinterForgeSettings.SERVER_LOG_MEMORY_LINES, batch_lines=_CinterForgeSettings.SERVER_LOG_BATCH_LINES)
        except Exception:
            self.server_close()
            raise
        if lan:
            try:
                self.discovery = _CinterForgeDiscovery.CinterForgeDiscovery(_CinterForgeSettings.ASSETS.parent, socket.gethostname(),
                                                       self.server_port, self.log_event)
            except (OSError, RuntimeError, AttributeError) as error:
                self.log_event('Bonjour unavailable (rebuild staged Host library): ' + str(error))
        self.origin = f'http://127.0.0.1:{self.server_port}'
        # Validate external credentials once at launch. Never send secrets to JS
        # or generate native shell bindings for unavailable commands.
        from runtime import CinterForgeCapabilities as _CinterForgeCapabilities
        self.capabilities = _CinterForgeCapabilities.detect()
        self.log_event('external capabilities: assets=' + str(self.capabilities['assets'])
                       + ' discord=' + str(self.capabilities['discord']))
        self.log_event('backend ready; platform=' + self.system + ' port=' + str(self.server_port))
        from runtime.CinterForgeDesktop import desktop_site
        site = desktop_site(self.builds)
        index = site / 'index.html'
        try:
            fingerprint = hashlib.sha256(index.read_bytes()).hexdigest()
        except FileNotFoundError:
            fingerprint = 'missing'
        except OSError as error:
            fingerprint = f'unreadable ({error})'
        self.log_event(f'WebApp root={site} index_sha256={fingerprint}')
        if self.browser_debug or os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer':
            self.log_event(f'developer host=Terminal policy=Full pid={os.getpid()} builds={self.builds} '
                           f'web_root={site} host_root={_CinterForgeSettings.ASSETS} '
                           f'index_sha256={fingerprint} server_log={self.log.path}')
            from runtime import CinterForgeHTTPAuthorization as authorization
            from runtime import CinterForgeCraftMasterMap as world_report
            for module in (authorization, world_report):
                path = Path(module.__file__)
                self.log_event(f'loaded runtime source: {path} sha256={hashlib.sha256(path.read_bytes()).hexdigest()}')
        # One guest supervisor belongs to this server owner, not to each tab
        # or remote browser. It delegates to the already-existing runtime.
        self.guest_supervisor = CinterForgeGuestSupervisor(
            self, sdk_root=_CinterForgeRuntimeBootstrap.sdk_root, runtime_logs_root=_CinterForgeSessions._runtime_logs_root,
            start_runtime_watchdog=_CinterForgeGuestShells._start_runtime_watchdog,
            guest_boot_cancel=_CinterForgeService._guest_boot_cancel,
            boot_runtime_guests=_CinterForgeVMOperations.boot_runtime_guests, stop_runtime_vm=_CinterForgeVMOperations.stop_runtime_vm,
            close_owned_guest_shells=_CinterForgeGuestShells._close_owned_guest_shells,
            new_owned_guest_shell=_CinterForgeGuestShells._new_owned_guest_shell,
            check_owned_guest_vnc=_CinterForgeGuestShells._check_owned_guest_vnc)

    def log_event(self, message: str) -> None:
        if self.browser_debug:
            from runtime.CinterForgeLogging import redact_debug_message
            message = redact_debug_message(message, (self.token, self.native_cookie,
                self.native_grant, self.cli_token, self.lan_cookie))
        self.log.append(message)
        if self.browser_debug:
            print(time.strftime('%Y-%m-%dT%H:%M:%S') + ' [Terminal] ' + message, flush=True)

    def serve_forever(self, poll_interval: float = 0.5) -> None:
        self._http_serving.set()
        try:
            super().serve_forever(poll_interval=poll_interval)
        finally:
            self._http_serving.clear()

    def stop(self) -> None:
        from runtime import CinterForgeAuthentication as _CinterForgeAuthentication
        from runtime import CinterForgeGuestShells as _CinterForgeGuestShells
        from runtime import CinterForgeService as _CinterForgeService
        from runtime import CinterForgeSessions as _CinterForgeSessions
        with self._stopping_lock:
            if self._stopping:
                return
            self._stopping = True
        # Signal the guest startup thread immediately. The native quit and
        # independent watchdog both need it to release the Colima lock before
        # attempting their own owned-VM shutdown.
        _CinterForgeService._guest_boot_cancel.set()
        # Release the primary listener before any potentially slow sidecar,
        # PTY, Bedrock or guest cleanup. The lifetime watchdog bounds crash cleanup.
        try:
            if self._http_serving.is_set():
                self.shutdown()
        finally:
            self.server_close()
        try:
            if self.sidecars is not None:
                self.sidecars.stop()
        finally:
            self.sidecars = None
            if self.lan:
                _CinterForgeAuthentication._remove_lan_owner(self)
        with self.account_service_lock:
            if self.account_service is not None:
                try:
                    self.account_service.stop()
                except Exception as error:
                    self.log_event(f'Local account service shutdown failed: {error}')
                finally:
                    self.account_service = None
        card_error = None
        with self.card_service_lock:
            if self.card_service is not None:
                try:
                    self.card_service.stop()
                except Exception as error:
                    card_error = error
                    self.log_event(f'CinterCore shutdown failed: {error}')
                finally:
                    self.card_service = None
        try:
            with self.converter_service_lock:
                if self.converter_service is not None:
                    try:
                        self.converter_service.stop()
                    except Exception as error:
                        self.log_event(f'Converter shutdown failed: {error}')
                        if card_error is None:
                            card_error = error
                    finally:
                        self.converter_service = None
            if self.discovery is not None:
                self.discovery.close()
            for item in list(self.sessions.values()):
                item.close()
            with self.code_sessions_lock:
                code_sessions = list(self.code_sessions.values())
                self.code_sessions.clear()
            for entry in code_sessions:
                if isinstance(entry, _CinterForgeSessions.CinterForgeTerminalSession) and not _CinterForgeGuestShells._is_owned_guest_shell(self, entry):
                    entry.close()
            _CinterForgeGuestShells._close_owned_guest_shells(self)
            self.sessions.clear()
            self.code_workspace.close()
            from runtime.CinterForgeCraftMasterMap import stop_owned_management
            stop_owned_management(self)
            # Guest VM is application-owned, not HTTP-reload-owned.
            if self.bedrock is not None:
                self.bedrock.stop()
            self.log_event('backend shutdown completed')
        finally:
            self.log.close()
        if card_error is not None:
            raise card_error


class CinterForgeHTTPRequestHandler(CinterForgeHTTPAuthorization, CinterForgeHTTPCode,
              CinterForgeHTTPRoutes, BaseHTTPRequestHandler):
    """Single request-handler class composed from three explicit API owners."""
    server: CinterForgeHTTPServer


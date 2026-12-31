"""Launch-time fail-closed external service capabilities.

Credentials are read by the existing Python providers only. This module
never returns, persists, logs or places credentials in shell initialization,
HTML, session logs or HTTP responses. Checks are real signed service requests,
not presence tests of config keys. Disconnected/unavailable services are hidden
until the next application launch by design.
"""
from __future__ import annotations

import threading
from typing import Callable


def _bounded_probe(check: Callable[[], bool], seconds: float = 6.0) -> bool:
    result: list[bool] = []

    def run():
        try:
            result.append(bool(check()))
        except Exception:
            result.append(False)

    thread = threading.Thread(target=run, daemon=True, name='cinterforge-credential-probe')
    thread.start()
    thread.join(seconds)
    return bool(result and result[0])


def _discord_identity() -> bool:
    from runtime import CinterForgeDiscord
    identity = CinterForgeDiscord._discord_api('/users/@me')
    return bool(isinstance(identity, dict) and str(identity.get('id', '')).isdigit()
                and identity.get('bot') is True)


def detect() -> dict[str, bool]:
    """Probe buckets and Discord concurrently; return only boolean grants."""
    from runtime.assets import CinterForgeAssetCloudflare
    checks = {
        'cloudflare_internal': lambda: CinterForgeAssetCloudflare.probe_read('internal'),
        'cloudflare_public': lambda: CinterForgeAssetCloudflare.probe_read('release'),
        'discord': _discord_identity,
    }
    results: dict[str, bool] = {}
    threads = []
    for name, check in checks.items():
        def call(key=name, fn=check):
            results[key] = _bounded_probe(fn)
        thread = threading.Thread(target=call, daemon=True, name='cinterforge-capability-' + name)
        thread.start()
        threads.append(thread)
    for thread in threads:
        thread.join(7.0)
    internal = results.get('cloudflare_internal', False)
    public = results.get('cloudflare_public', False)
    return {'cloudflare_internal': internal, 'cloudflare_public': public,
            'assets': internal or public, 'packs': False,  # Enabled when pack commands are implemented
            'publish': internal or public, 'discord': results.get('discord', False)}


# Test grants are held by the existing native HTTP owner, never by the cart,
# a hosted account or the user's installed Packs. Restart restores account access.
_TEST_PRODUCTS = {
    'code': {'code'}, 'publisher': {'publisher'}, 'voxel': {'voxel'},
    'media': {'media'}, 'identifire': {'identifire'}, 'vault': {'vault'},
    'developer': {'code', 'publisher'}, 'designer': {'voxel', 'media'},
    'collectors': {'identifire', 'vault'},
    'studio': {'code', 'publisher', 'voxel', 'media', 'identifire', 'vault'},
}


class DevelopmentEntitlements:
    def __init__(self, enabled: bool):
        self.enabled = enabled
        self._testing = False
        self._account = True  # Real account grants are the default, even in development.
        self._grants = set()
        self._revision = 0
        self._lock = threading.RLock()

    def snapshot(self):
        with self._lock:
            capabilities = set().union(*(_TEST_PRODUCTS[sku] for sku in self._grants))
            return {'test_mode': self._testing, 'account_mode': self._account, 'revision': self._revision,
                    'granted_skus': sorted(self._grants),
                    'entitlements': sorted(capabilities),
                    'workspace_access': 'Account' if self._account else ('Test' if self._testing else 'Full')}

    def apply(self, action, skus=()):
        if not self.enabled:
            raise PermissionError('Entitlement tests require local development mode')
        if action not in ('reset', 'full', 'account', 'grant', 'revoke', 'checkout'):
            raise ValueError('Unknown entitlement test operation')
        if not isinstance(skus, (list, tuple)) or any(
                not isinstance(sku, str) or sku not in _TEST_PRODUCTS for sku in skus):
            raise ValueError('Unknown or unsupported test SKU')
        if ((action in ('reset', 'full', 'account') and skus) or
                (action in ('grant', 'revoke') and len(skus) != 1) or
                (action == 'checkout' and not skus)):
            raise ValueError('Invalid test SKU count')
        with self._lock:
            if action in ('reset', 'full', 'account'):
                self._testing = action == 'reset'
                self._account = action == 'account'
                self._grants.clear()
            else:
                if not self._testing:
                    raise ValueError('Run entitlements reset to enter test mode first')
                if action == 'revoke':
                    self._grants.difference_update(skus)
                else:
                    self._grants.update(skus)
            self._revision += 1
            return self.snapshot()

    def terminal_play_only(self):
        with self._lock:
            return not self.enabled or self._account

    def permits(self, *capabilities):
        with self._lock:
            return not self._account and (not self._testing or bool(set(capabilities).intersection(self.snapshot()['entitlements'])))


def test_entitlement_required(handler, *capabilities):
    """Gate selected native paid routes only in isolated entitlement tests."""
    state = getattr(handler.server, 'development_entitlements', None)
    if state is None:
        return False
    if not state.enabled or state.snapshot().get('account_mode'):
        from runtime.CinterForgeAccountTransport import account_rights
        if set(capabilities).intersection(account_rights(handler)):
            return False
        handler._json(403, {'error': 'Account entitlement required: ' + ' or '.join(capabilities)})
        return True
    if state.permits(*capabilities):
        return False
    handler._json(403, {'error': 'Test entitlement required: ' + ' or '.join(capabilities)})
    return True


def craftmaster_publisher_allowed(handler):
    """Private controller peer only; resolve the existing grant on each request."""
    state = handler.server.development_entitlements
    if state.enabled and not state.snapshot()['account_mode']:
        return state.permits('publisher')
    from runtime.CinterForgeAccountTransport import verified_account_rights
    return 'publisher' in verified_account_rights(handler)

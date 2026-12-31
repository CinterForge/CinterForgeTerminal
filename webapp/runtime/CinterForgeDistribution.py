"""Native Store bridge to the canonical public Terminal distribution receipts.

No account credentials leave the local service. Missing or ambiguous receipts
are not evidence of an up-to-date installation.
"""
from __future__ import annotations

import http.client
import json
import os
import plistlib
import re
import webbrowser
from email.utils import parsedate_to_datetime
from urllib.parse import urlsplit

from runtime.CinterForgeAccountTransport import account_environment
from runtime.CinterForgeSettings import ASSETS, CINTERFORGE_TERMINAL_RELEASE, PUBLIC_DISTRIBUTION

DOWNLOADS = {'mac': 'CinterForgeTerminal-mac.dmg',
             'win': 'CinterForgeTerminal-win-msi.zip',
             'linux': 'CinterForgeTerminal-linux.zip'}
FOUR = 'cinterforge.terminal.four-artifact-release.v1'
SCOPED = 'cinterforge.terminal.scoped-distribution.v1'


def channel_for(owner):
    return ('beta' if os.environ.get('CINTER_TERMINAL_RUNTIME_MODE') == 'developer'
            or account_environment(owner) != 'production' else 'release')


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r'\d{1,6}(?:\.\d{1,6}){2,3}', value):
        raise ValueError('Invalid Terminal release')
    return tuple(map(int, value.split('.')))


def stamp(value):
    return value if type(value) is int and value > 0 else None


def installed(owner):
    release = ASSETS.parent.name
    try:
        version(release)
    except ValueError:
        release = CINTERFORGE_TERMINAL_RELEASE
    created = None
    try:
        if owner.system == 'mac':
            path = owner.builds.parent.parent / 'Info.plist'
            with path.open('rb') as stream:
                created = stamp(plistlib.load(stream).get('CinterForgeBuildCreatedMS'))
        else:
            path = owner.builds.parent / 'InstallManifest.json'
            manifest = json.loads(path.read_text(encoding='utf-8'))
            if manifest.get('schema') == 'cinterforge.native-install.v1' and manifest.get('platform') == owner.system:
                version(manifest['release'])
                release = manifest['release']
                created = stamp(manifest.get('build_created_ms'))
    except (OSError, ValueError, KeyError, TypeError, plistlib.InvalidFileException):
        pass
    return release, created


def base_for(channel):
    return PUBLIC_DISTRIBUTION + ('/beta' if channel == 'beta' else '')


def read_receipt(base, name):
    url = urlsplit(base + '/' + name)
    connection = http.client.HTTPSConnection(url.hostname, timeout=6)
    try:
        connection.request('GET', url.path, headers={'Cache-Control': 'no-cache', 'Accept': 'application/json'})
        response = connection.getresponse()
        if response.status == 404:
            return None
        if response.status != 200:
            raise ValueError('Distribution receipt HTTP ' + str(response.status))
        data = response.read(1024 * 1024 + 1)
        if len(data) > 1024 * 1024:
            raise ValueError('Distribution receipt too large')
        try:
            modified = parsedate_to_datetime(response.getheader('Last-Modified', '')).timestamp()
        except (TypeError, ValueError, OverflowError):
            modified = None
        return json.loads(data), modified
    finally:
        connection.close()


def valid_artifact(item):
    return (isinstance(item, dict) and type(item.get('bytes')) is int and item['bytes'] > 0
            and isinstance(item.get('sha256'), str) and re.fullmatch(r'[0-9a-f]{64}', item['sha256']))


def published(channel, platform):
    base = base_for(channel)
    filename = 'CinterForgeTerminal-' + platform + ('.dmg' if platform == 'mac' else '.zip')
    candidates = []
    for name in ('four-artifacts.json', platform + '-artifacts.json'):
        result = read_receipt(base, name)
        if result is None:
            continue
        doc, modified = result
        release = doc['release']; version(release)
        if name == 'four-artifacts.json' and doc['schema'] == FOUR:
            item = doc['artifacts'][platform]
            if item.get('filename') != filename:
                raise ValueError('Invalid distribution filename')
            installer = doc.get('installers', {}).get('win-msi') if platform == 'win' else item
        elif (name != 'four-artifacts.json' and doc['schema'] == SCOPED
              and doc.get('target') == platform and doc.get('channel') == channel):
            item = doc['artifacts'][filename]
            installer = doc['artifacts'].get(DOWNLOADS[platform])
        else:
            raise ValueError('Invalid distribution receipt')
        if not valid_artifact(item) or not valid_artifact(installer):
            raise ValueError('Missing or invalid distribution artifact')
        candidates.append(((release, stamp(item.get('build_created_ms')), item['sha256']), modified))
    if not candidates:
        raise ValueError('No published distribution receipt')
    if len(candidates) == 1 or candidates[0][0] == candidates[1][0]:
        return candidates[0][0][:2]
    if any(item[1] is None for item in candidates) or candidates[0][1] == candidates[1][1]:
        raise ValueError('Conflicting distribution receipts')
    return max(candidates, key=lambda item: item[1])[0][:2]


def compare(local, remote):
    a, created = local; b, published_ms = remote
    va, vb = version(a), version(b)
    if va != vb:
        return ('available', 'Update available') if vb > va else ('ahead', 'Installed release is newer')
    if created is None or published_ms is None:
        return 'unknown', 'Same release; exact build age unavailable'
    if published_ms > created:
        return 'available', 'Newer build available'
    if published_ms < created:
        return 'ahead', 'Installed build is newer'
    return 'current', 'Same build date'


def status(owner):
    channel = channel_for(owner)
    platform = owner.system
    local = installed(owner)
    result = {'channel': channel, 'platform': platform,
              'downloads': {key: base_for(channel) + '/' + name for key, name in DOWNLOADS.items()},
              'update': 'unknown', 'message': f'Installed {local[0]} · Published build not verified'}
    if platform not in DOWNLOADS:
        return result
    try:
        remote = published(channel, platform)
        result['update'], label = compare(local, remote)
        result['message'] = f'Installed {local[0]} · Published {remote[0]} · {label}'
    except (OSError, ValueError, KeyError, TypeError, AttributeError, http.client.HTTPException):
        pass
    return result


def serve_distribution(handler, method):
    from runtime.CinterForgeDesktop import native_request
    route = urlsplit(handler.path)
    prefix = '/api/terminal/distribution'
    if route.path != prefix and not route.path.startswith(prefix + '/'):
        return False
    if route.query or not native_request(handler):
        handler._json(403, {'error': 'Native Terminal request required'})
        return True
    if route.path == prefix and method == 'GET':
        handler._json(200, status(handler.server))
    elif method == 'POST' and route.path.startswith(prefix + '/download/'):
        platform = route.path.removeprefix(prefix + '/download/')
        if platform not in DOWNLOADS or handler.headers.get('Origin') != 'http://' + handler.headers['Host']:
            handler._json(403, {'error': 'Invalid native download request'})
        else:
            try:
                opened = webbrowser.open(base_for(channel_for(handler.server)) + '/' + DOWNLOADS[platform], new=2)
            except (OSError, webbrowser.Error):
                opened = False
            handler._json(200 if opened else 503, {'opened': opened})
    else:
        handler._json(404, {'error': 'Unknown distribution request'})
    return True

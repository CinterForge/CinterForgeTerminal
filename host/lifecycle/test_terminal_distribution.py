"""Offline native Store and build receipt contracts; not live CDN acceptance."""
import os
import sys
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'webapp'))
from runtime import CinterForgeDistribution as distribution


class TerminalDistributionTests(unittest.TestCase):
    def test_channel_and_downloads(self):
        for mode, environment, expected in [('developer', 'production', 'beta'),
                                             ('installed', 'staging', 'beta'),
                                             ('installed', 'production', 'release')]:
            with patch.dict(os.environ, {'CINTER_TERMINAL_RUNTIME_MODE': mode}), \
                    patch.object(distribution, 'account_environment', return_value=environment), \
                    patch.object(distribution, 'installed', return_value=('2026.11.23', 1)), \
                    patch.object(distribution, 'published', side_effect=ValueError('Unavailable')):
                result = distribution.status(SimpleNamespace(system='mac'))
                self.assertEqual(result['channel'], expected)
                self.assertEqual(result['update'], 'unknown')
                self.assertEqual(set(result['downloads']), {'mac', 'win', 'linux'})
                for platform, url in result['downloads'].items():
                    self.assertEqual(url, distribution.base_for(expected) + '/' + distribution.DOWNLOADS[platform])

    def test_release_and_same_release_build_comparison(self):
        compare = distribution.compare
        self.assertEqual(compare(('2026.9.1', 5), ('2026.11.23', 1))[0], 'available')
        self.assertEqual(compare(('2026.11.23', 1), ('2026.9.1', 5))[0], 'ahead')
        self.assertEqual(compare(('2026.11.23', 10), ('2026.11.23', 20))[0], 'available')
        self.assertEqual(compare(('2026.11.23', 20), ('2026.11.23', 10))[0], 'ahead')
        self.assertEqual(compare(('2026.11.23', 20), ('2026.11.23', 20))[0], 'current')
        self.assertEqual(compare(('2026.11.23', None), ('2026.11.23', 20))[0], 'unknown')
        self.assertEqual(compare(('2026.11.23', 20), ('2026.11.23', None))[0], 'unknown')

    def test_scoped_and_all_platform_receipts(self):
        filename = distribution.DOWNLOADS['mac']
        entry = {'filename': filename, 'bytes': 100, 'sha256': 'a'*64, 'build_created_ms': 20}
        all_platform = {'schema': distribution.FOUR, 'release': '2026.11.23', 'artifacts': {'mac': entry}}
        scoped = {'schema': distribution.SCOPED, 'release': '2026.11.23', 'target': 'mac', 'channel': 'beta',
                  'artifacts': {filename: {**entry, 'build_created_ms': 30, 'sha256': 'b'*64}}}
        with patch.object(distribution, 'read_receipt', side_effect=[(all_platform, 1), (scoped, 2)]):
            self.assertEqual(distribution.published('beta', 'mac'), ('2026.11.23', 30))
        with patch.object(distribution, 'read_receipt', side_effect=[(all_platform, 2), (scoped, 1)]):
            self.assertEqual(distribution.published('beta', 'mac'), ('2026.11.23', 20))
        with patch.object(distribution, 'read_receipt', side_effect=[(all_platform, 2), (scoped, 2)]):
            with self.assertRaisesRegex(ValueError, 'Conflicting'):
                distribution.published('beta', 'mac')
        with patch.object(distribution, 'read_receipt', side_effect=[None, (scoped, 2)]):
            self.assertEqual(distribution.published('beta', 'mac'), ('2026.11.23', 30))
        with patch.object(distribution, 'read_receipt', side_effect=[(all_platform, 1), None]):
            self.assertEqual(distribution.published('beta', 'mac'), ('2026.11.23', 20))

    def test_missing_windows_installer_is_not_verified(self):
        entry = {'filename': 'CinterForgeTerminal-win.zip', 'bytes': 100, 'sha256': 'a'*64}
        doc = {'schema': distribution.FOUR, 'release': '2026.11.23', 'artifacts': {'win': entry}}
        with patch.object(distribution, 'read_receipt', return_value=(doc, 1)):
            with self.assertRaisesRegex(ValueError, 'artifact'):
                distribution.published('release', 'win')

    def test_packaged_build_timestamp_is_retained_on_unchanged_build(self):
        from host.lifecycle import unpacked_release as lifecycle
        from host.lifecycle import universal_package as up
        root = Path(__file__).resolve().parents[3] / 'Builds/Intermediates/CinterForgeTerminal/DistributionTest'
        root.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='build-', dir=root) as scratch:
            builds = Path(scratch) / 'Builds'; builds.mkdir()
            app = up.APP_ROOTS['linux']
            name = app + '/InstallManifest.json'
            assets = {name: json.dumps({'schema': 'cinterforge.native-install.v1',
                                       'platform': 'linux', 'release': '2026.11.23', 'files': []}).encode(),
                      app + '/fixture': b'first'}
            with patch.object(up, '_app_assets', return_value=assets), \
                    patch.object(up, '_require_terminal_resource_pack'), \
                    patch.object(lifecycle.time, 'time_ns', return_value=100_000_000):
                # The fixture returns a fresh inventory each time, as the real owner does.
                with patch.object(up, '_app_assets', side_effect=lambda *a: assets.copy()):
                    lifecycle.build_four(builds, release='2026.11.23', targets=('linux',))
                    record = lifecycle._load(builds, '2026.11.23')['targets']['linux']
                    self.assertEqual(record['build_created_ms'], 100)
                    manifest = json.loads(Path(record['files'][name]['source']).read_text())
                    self.assertEqual(manifest['build_created_ms'], 100)
                    with patch.object(lifecycle.time, 'time_ns', return_value=200_000_000):
                        lifecycle.build_four(builds, release='2026.11.23', targets=('linux',))
                        self.assertEqual(lifecycle._load(builds, '2026.11.23')['targets']['linux']['build_created_ms'], 100)
                        assets[app + '/fixture'] = b'second'
                        lifecycle.build_four(builds, release='2026.11.23', targets=('linux',))
                        self.assertEqual(lifecycle._load(builds, '2026.11.23')['targets']['linux']['build_created_ms'], 200)
        root.rmdir()

    def test_native_download_requires_native_origin_and_fixed_platform(self):
        replies = []
        handler = SimpleNamespace(path='/api/terminal/distribution/download/mac',
                                  headers={'Host': '127.0.0.1:20300', 'Origin': 'http://127.0.0.1:20300'},
                                  server=SimpleNamespace(), _json=lambda code, body: replies.append(code))
        with patch('runtime.CinterForgeDesktop.native_request', return_value=True), \
                patch.object(distribution, 'channel_for', return_value='beta'), \
                patch.object(distribution.webbrowser, 'open', return_value=True) as launch:
            self.assertTrue(distribution.serve_distribution(handler, 'POST'))
            launch.assert_called_once_with(distribution.base_for('beta') + '/' + distribution.DOWNLOADS['mac'], new=2)
            handler.path = '/api/terminal/distribution/download/other'
            distribution.serve_distribution(handler, 'POST')
            handler.path = '/api/terminal/distribution/download/mac'
            handler.headers['Origin'] = 'https://evil.example'
            distribution.serve_distribution(handler, 'POST')
            self.assertEqual(replies, [200, 403, 403])
            self.assertEqual(launch.call_count, 1)
        with patch('runtime.CinterForgeDesktop.native_request', return_value=False):
            distribution.serve_distribution(handler, 'GET')
            self.assertEqual(replies[-1], 403)


if __name__ == '__main__':
    unittest.main()

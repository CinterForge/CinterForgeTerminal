"""Windows ZIP-backed MSI regression tests; no obsolete external CAB producer."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile, ZIP_STORED

from host.windows import msi_installer as msi, windows_environment as env
from host.lifecycle import target_publish as tp, unpacked_release as release


def sha(data):
    return hashlib.sha256(data).hexdigest()


class ZIPInstallerTests(unittest.TestCase):
    def test_large_inventory_no_msi_component_or_cab_limit(self):
        files = {f'CinterForge Terminal/Builds/Runtime/{i//1000:03}/{i:06}.bin': {'bytes': 132087} for i in range(85113)}
        msi.preflight_payload(files)
        msi.preflight_payload({'CinterForge Terminal/large.bin': {'bytes': 6 * 1024**3}})
        artwork = dict.fromkeys(('icon','banner','dialog'),Path('/fixture/artwork'))
        payload = {'sha256':'a'*64,'bytes':5430000000,'files':len(files),'release':'2026.11.23'}
        root=ET.fromstring(msi._document({'README.md': Path('/fixture/README.md')},release=payload['release'],artwork=artwork,helper=Path('/fixture/Payload.dll'),payload=payload))
        ns={'w':msi.NS}
        self.assertEqual(len(root.findall('.//w:Component',ns)),1)
        self.assertEqual(len(root.findall('.//w:File',ns)),1)
        self.assertEqual(len(root.findall('.//w:MediaTemplate',ns)),1)
        self.assertNotEqual(msi._product_code(payload['release'],payload_sha='a'*64),msi._product_code(payload['release'],payload_sha='b'*64))

    def test_reject_ambiguous_paths(self):
        for names in [('a/b','A/c'),('a','a/b'),('../a',),('a/CON.txt',),('a/x.',),('a/x:stream',)]:
            with self.subTest(names=names),self.assertRaises(RuntimeError):
                msi.preflight_payload({'CinterForge Terminal/'+n:{'bytes':1} for n in names})

    def test_transaction_order_and_64_bit_metadata(self):
        payload={'sha256':'a'*64,'bytes':5430000000,'files':85113,'release':'2026.11.23'}
        rows,schedule=msi._action_rows(payload,{'InstallValidate':1400,'InstallFiles':4000,'RemoveFiles':3500})
        actions={r['Action']:r for r in rows};seq={r['Action']:int(r['Sequence']) for r in schedule}
        self.assertEqual(actions['CFApplyPayload']['Type'],'3073')
        self.assertEqual(actions['CFRollbackInstall']['Type'],'3329')
        self.assertEqual(actions['CFCommitPayload']['Type'],'3585')
        self.assertIn('5430000000|85113',actions['SetCFApplyPayload']['Target'])
        self.assertLess(seq['CFRollbackRemove'],seq['CFRemovePayload'])
        self.assertLess(seq['CFRemovePayload'],3500)
        self.assertGreater(seq['CFRollbackInstall'],4000)
        self.assertLess(seq['CFRollbackInstall'],seq['CFApplyPayload'])
        self.assertLess(seq['CFApplyPayload'],seq['CFCommitPayload'])
        self.assertIn('NOT UPGRADINGPRODUCTCODE',msi.REMOVE_CONDITION)

    def test_complete_bundle_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);db=root/tp.MSI_NAME;db.write_bytes(b'database')
            raw=root/tp.WINDOWS_PAYLOAD_NAME
            with ZipFile(raw,'w') as z:z.writestr('a','application')
            payload={'filename':raw.name,'sha256':sha(raw.read_bytes()),'bytes':raw.stat().st_size}
            rec={'sha256':sha(db.read_bytes()),'bytes':db.stat().st_size,'payload':payload}
            tp.seal_msi_bundle(root,db,rec)
            bundle=root/tp.MSI_ZIP_NAME
            self.assertTrue(tp._zip_contains_msi(bundle,sha256=rec['sha256'],size=rec['bytes'],payload=payload))
            with ZipFile(bundle) as z:
                self.assertEqual(z.read(raw.name),raw.read_bytes());self.assertEqual(z.getinfo(raw.name).compress_type,ZIP_STORED)
            with ZipFile(bundle,'a') as z:z.writestr('extra','x')
            self.assertFalse(tp._zip_contains_msi(bundle,sha256=rec['sha256'],size=rec['bytes'],payload=payload))

    def test_atomic_receipt(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'receipt.json';msi._atomic_json(path,{'value':1})
            msi._atomic_json(path,{'value':2});self.assertEqual(json.loads(path.read_text()),{'value':2})
            self.assertEqual(list(Path(d).iterdir()),[path])

    def test_full_idt_output(self):
        result=env._run([sys.executable,'-c',"print('header'); print('x'*2200000)"],quiet=True,full_output=True)
        self.assertTrue(result.stdout.startswith('header\n')); self.assertGreater(len(result.stdout),2200000)

    def test_publish_consumes_owner_distribution_not_r2_prefix(self):
        from host.lifecycle import universal_package as up
        from host.mac import mac_dmg
        from host.publishing import cloudflare_r2_sync as r2
        with tempfile.TemporaryDirectory() as d:
            builds = Path(d) / 'Builds'
            root = builds / 'Applications/CinterForgeTerminal/Distribution'
            root.mkdir(parents=True)
            version = up.HOST_RELEASE
            signed = (builds / 'Applications/CinterForgeTerminal/Prepared/MacSigned/MacSignedRelease' /
                      up.APP_ROOTS['mac'])
            signed.mkdir(parents=True)
            entries = {target: {'fingerprint': target, 'files': {}} for target in up.APP_TARGETS}
            files = {'linux': {up.APP_ROOTS['linux'] + '/README.md': b'linux'},
                     'win': {up.WINDOWS_SHELL_PREFIX + name: b'MZfixture' for name in up.WINDOWS_SHELL_REQUIRED}}
            files['win'][up._windows_discovery_member(version)] = b'MZfixture'
            for target, items in files.items():
                for name, data in items.items():
                    path = builds / 'Inputs' / target / name
                    path.parent.mkdir(parents=True, exist_ok=True)
                    path.write_bytes(data)
                    entries[target]['files'][name] = {'source': str(path), 'bytes': len(data),
                                                     'sha256': sha(data), 'stat': release._stat(path)}
            def create_mac(app, path, builds, **kwargs):
                path.write_bytes(b'dmg fixture')
                return {'filename': path.name, 'bytes': path.stat().st_size,
                        'sha256': sha(path.read_bytes()), 'format': 'dmg',
                        'layout': mac_dmg.OFFLINE_LAYOUT, 'notarized': False}
            def create_msi(*args, **kwargs):
                db = root / tp.MSI_NAME
                db.write_bytes(b'database fixture')
                payload = {k:kwargs['payload'][k] for k in ('filename','bytes','sha256','files')}
                payload['release'] = version
                rec = {'filename': db.name, 'release': version, 'sha256': sha(db.read_bytes()),
                       'bytes': db.stat().st_size, 'payload': payload}
                bundle = tp.seal_msi_bundle(root, db, rec)
                return {**rec, 'bundle_bytes': bundle['bytes'], 'bundle_sha256': bundle['sha256']}
            # Prepare via the actual producer and use real Linux/Windows ZIP
            # and installer bundle verification; native compiler/DMG and R2 are doubles.
            with patch.object(release, '_load', return_value={'targets': entries}), \
                 patch.object(release, '_check_mac_topology'), \
                 patch.object(msi, 'preflight_payload'), patch.object(msi, 'publish', side_effect=create_msi), \
                 patch.object(mac_dmg, 'create_offline_dmg', side_effect=create_mac), \
                 patch.object(mac_dmg, 'verify_dmg'), \
                 patch.object(up, '_cloudflare_config', return_value={'bucket': 'fixture'}), \
                 patch.object(r2, '_list_remote', return_value={}) as listing:
                result = up.publish_four(builds, channel='dryrun')
                self.assertEqual(Path(result['distribution']), root)
                self.assertIn(tp.MSI_ZIP_NAME, result['files'])
                self.assertFalse((builds / up.CLOUDFLARE_OBJECT_ROOT).exists())
                self.assertEqual([call.args[1] for call in listing.call_args_list],
                                 ['CinterForgeTerminal/Distribution'] * 2)
                self.assertEqual(up._publish_destination('beta')[1], 'CinterForgeTerminal/Distribution/beta')
                # Public HTTP-only retry must read the very same local manifest.
                receipt = builds / 'Applications/CinterForgeTerminal/Publish/Receipts/beta' / version / 'cloudflare.json'
                receipt.parent.mkdir(parents=True)
                receipt.write_text(json.dumps({'schema': up.FOUR_SCHEMA, 'release': version,
                    'channel': 'beta', 'bucket': 'cinterforge', 'prefix': up._publish_destination('beta')[1],
                    'roundtrip': 'sha256-verified', 'files': result['files']}))
                with patch.object(up, '_verify_public_urls'):
                    self.assertEqual(up.verify_public_four(builds, channel='beta')['public_http'], 'verified')
                with patch.object(up, '_download_four_to') as download:
                    up.fetch_four(builds)
                    self.assertEqual(download.call_args.args[3], root)
                # A stale duplicate tree cannot hide damage to the owner output.
                stale = builds / up.CLOUDFLARE_OBJECT_ROOT
                stale.mkdir(parents=True)
                (stale / 'four-artifacts.json').write_bytes((root / 'four-artifacts.json').read_bytes())
                (root / up.artifact_filename('linux')).write_bytes(b'changed')
                with self.assertRaisesRegex(RuntimeError, 'Missing or changed release package'):
                    up._distribution_files(builds, version)

    def test_checkpoint_after_failed_msi(self):
        with tempfile.TemporaryDirectory() as d:
            builds=Path(d)/'Builds';builds.mkdir();calls=[]
            up=SimpleNamespace(HOST_RELEASE='2026.11.0',APP_TARGETS=('linux','win'),APP_ROOTS={'linux':'linux','win':'win'},FOUR_SCHEMA='test',artifact_filename=lambda t:t+'.zip')
            def write(path,inputs,**kw):
                calls.append(kw['target']);path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(b'archive');return {'bytes':7,'sha256':sha(b'archive'),'format':'zip'}
            up._write_release_zip=write
            receipt={'targets':{k:{'fingerprint':k,'files':{}} for k in ('linux','win')}}
            with patch.object(release,'_up',return_value=up),patch.object(release,'_load',return_value=receipt),patch.object(msi,'preflight_payload'),patch.object(msi,'publish',side_effect=RuntimeError('compiler failed')):
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError,'compiler failed'):release.prepare_publish_packages(builds)
                self.assertEqual(calls,['linux','win'])
                root=builds/'Applications/CinterForgeTerminal/Distribution'
                self.assertFalse((root/'four-artifacts.json').exists())
                self.assertEqual(set(json.loads((root/'four-artifacts-checkpoint.json').read_text())['artifacts']),{'linux','win'})



class NativeReferencePayloadTests(unittest.TestCase):
    """Actual shared extraction/transaction implementation on Linux, not MSI acceptance."""
    @classmethod
    def setUpClass(cls):
        if sys.platform != 'linux' or not shutil.which('g++') or not Path('/usr/include/archive.h').is_file() or not Path('/usr/include/openssl/evp.h').is_file():
            raise unittest.SkipTest('Linux libarchive/OpenSSL reference toolchain unavailable; native Windows acceptance is separate')
        parent=Path(__file__).resolve().parents[3]/'Builds/Intermediates/CinterForgeTerminal/WindowsMSI/Reference'
        parent.mkdir(parents=True,exist_ok=True)
        cls.temp=tempfile.TemporaryDirectory(dir=parent);cls.addClassCleanup(cls.temp.cleanup)
        cls.base=Path(cls.temp.name);cls.runner=cls.base/'InstallerPayloadReference'
        subprocess.run(['g++','-std=c++17','-O2','-Wall','-Wextra','-Werror','-I',str(msi._rapidjson_headers()),str(msi.HELPER_SOURCE),'-larchive','-lcrypto','-o',str(cls.runner)],check=True)

    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(dir=self.base);self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.app=self.root/'CinterForge'/'CinterForge Terminal'
        self.work=self.app.parent/'CinterForge Terminal Installer Transaction'

    def make_payload(self, body=b'new', extra=None, corrupt=False):
        from host.lifecycle import universal_package as up
        files={'CinterForge Terminal/CinterForge Terminal.exe':body,'CinterForge Terminal/Terminal.cmd':b'@echo off'}
        if extra: files.update(extra)
        raw=self.root/tp.WINDOWS_PAYLOAD_NAME
        manifest={'schema':up.FOUR_SCHEMA,'target':'win','release':'2026.11.23','root':'CinterForge Terminal','files':{n:{'bytes':len(v),'sha256':sha(v),'mode':420} for n,v in files.items()}}
        if corrupt: manifest['files']['CinterForge Terminal/CinterForge Terminal.exe']['sha256']='0'*64
        with ZipFile(raw,'w',allowZip64=True) as z:
            for n,v in files.items():
                with z.open(n,'w',force_zip64=True) as out:out.write(v)
            z.writestr('release-manifest.json',json.dumps(manifest))
        return (raw,sha(raw.read_bytes()),'2026.11.23',raw.stat().st_size,len(files))

    def invoke(self,operation,*args,ok=True):
        proc=subprocess.run([str(self.runner),operation,str(self.app),*map(str,args)],capture_output=True,text=True)
        self.assertEqual(proc.returncode==0,ok,proc.stderr)
        return proc

    def old(self):
        self.app.mkdir(parents=True);(self.app/'CinterForge Terminal.exe').write_bytes(b'old');(self.app/'Terminal.cmd').write_bytes(b'old')

    def test_install_repair_uninstall_rollback(self):
        self.old();payload=self.make_payload()
        self.invoke('install',*payload);self.assertEqual((self.app/'CinterForge Terminal.exe').read_bytes(),b'new')
        self.invoke('rollback');self.assertEqual((self.app/'CinterForge Terminal.exe').read_bytes(),b'old');self.assertFalse(self.work.exists())
        self.invoke('install',*payload);self.invoke('commit');self.assertFalse(self.work.exists())
        self.invoke('remove');self.assertFalse(self.app.exists());self.invoke('rollback');self.assertTrue(self.app.exists())
        self.invoke('remove');self.invoke('commit');self.assertFalse(self.app.exists());self.assertFalse(self.work.exists())

    def test_wrong_hash_and_corrupt_manifest_preserve_old(self):
        self.old();payload=self.make_payload();wrong=(payload[0],'0'*64,*payload[2:])
        self.invoke('install',*wrong,ok=False);self.invoke('rollback')
        self.assertEqual((self.app/'CinterForge Terminal.exe').read_bytes(),b'old')
        self.invoke('install',*self.make_payload(corrupt=True),ok=False);self.invoke('rollback')
        self.assertEqual((self.app/'CinterForge Terminal.exe').read_bytes(),b'old');self.assertFalse(self.work.exists())

    def test_interrupted_candidate_recovery(self):
        self.old();self.invoke('install',*self.make_payload(b'interrupted'))
        # No commit/rollback: next operation must restore the old version first.
        self.invoke('install',*self.make_payload(b'next'));self.invoke('rollback')
        self.assertEqual((self.app/'CinterForge Terminal.exe').read_bytes(),b'old');self.assertFalse(self.work.exists())

    def test_path_traversal_and_symlink_rejected(self):
        self.old();self.invoke('install',*self.make_payload(extra={'CinterForge Terminal/../escape':b'x'}),ok=False);self.invoke('rollback')
        outside=self.root/'outside';outside.write_bytes(b'keep');(self.app/'symlink').symlink_to(outside)
        self.invoke('remove',ok=False);self.assertEqual(outside.read_bytes(),b'keep')

    def test_cancel_mid_extraction_and_restore(self):
        self.old()
        payload=self.make_payload(extra={f'CinterForge Terminal/Data/{i}.txt':b'x' for i in range(256)})
        self.invoke('cancel',*payload,ok=False)
        self.invoke('rollback');self.assertEqual((self.app/'CinterForge Terminal.exe').read_bytes(),b'old');self.assertFalse(self.work.exists())

    def test_unicode_names(self):
        payload=self.make_payload(extra={'CinterForge Terminal/Data/Café-雪.txt':b'content'})
        self.invoke('install',*payload);self.invoke('commit')
        self.assertEqual((self.app/'Data'/'Café-雪.txt').read_bytes(),b'content')

    def test_zip64_file_count(self):
        # A real ZIP64 central directory with the same file count as the failing real MSI.
        extra={f'CinterForge Terminal/Builds/{i//1000:03}/{i:06}.txt':b'' for i in range(85111)}
        payload=self.make_payload(extra=extra)
        self.invoke('install',*payload);self.invoke('commit')
        self.assertEqual(sum(p.is_file() for p in self.app.rglob('*')),85113)
        self.assertFalse(self.work.exists())


class AbandonedMSIRecoveryTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        from host.lifecycle.CinterForgeLifecycleVM import CinterForgeLifecycleVM
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        root = Path(self.temp.name)
        builds = root/'Builds'; builds.mkdir()
        self.vm = CinterForgeLifecycleVM(builds)
        self.env = {'CINTERFORGE_ROOT': str(root/'CinterForge')}
        self.log = Path(self.env['CINTERFORGE_ROOT'])/'Logs/CinterForgeTerminal/Lifecycle/publish-cfterminal-all-beta.log'
        self.log.parent.mkdir(parents=True)
        self.lock = builds/'Intermediates/CinterForgeTerminal/WindowsMSI/Publish/.publish.lock'
        self.lock.parent.mkdir(parents=True); self.lock.touch()
        self.cid = 'a'*64
        self.log_text = ('[WINDOWS MSI] FAIL wixl native x64 MSI compiler (1200s elapsed)\n'
                         '[CinterForgeTerminal] Leaving t running: active containers: '
                         +self.cid+'|old-job|cinterforge-terminal-windows-cross:abc123|Up 20 minutes\n'
                         '[CinterForgeTerminal] FAIL: Cinter publish cfterminal all beta (exit 1, 1234.5s)\n')
        self.log.write_text(self.log_text)
        work = '/builds/Intermediates/CinterForgeTerminal/WindowsMSI/Publish/Candidate-test'
        script = ('scratch=$(mktemp -d /tmp/cinterforge-msi.XXXXXXXX)\n'
                  'wixl --arch x64 --output "$scratch/installer.msi" "$input" "$@"\n'
                  'msiinfo tables "$scratch/installer.msi" >/dev/null\n')
        self.info = {'Id': self.cid, 'State': {'Running': True}, 'HostConfig': {'AutoRemove': True},
                     'Config': {'Image': 'cinterforge-terminal-windows-cross:abc123', 'WorkingDir': work,
                                'Cmd': ['sh','-c',script,'cinterforge-msi',work+'/Installer.wxs',work+'/CinterForgeTerminal-win.msi']},
                     'Mounts': [{'Type':'bind','Destination':'/builds','Source':'/host/mac'+str(builds)},
                                {'Type':'bind','Destination':'/source','Source':'/host/mac'+str(Path(__file__).resolve().parents[2]),'RW':False},
                                {'Type':'bind','Destination':'/run/cinterforge','Source':'/host/mac'+self.env['CINTERFORGE_ROOT']}]}
        self.calls = []
        self.vm.native_owner_active = lambda env: False
        def call(docker, env, *args, **kwargs):
            self.calls.append(args)
            return subprocess.CompletedProcess(args, 0, json.dumps([self.info]) if args[0]=='container' else '', '')
        self.vm.docker_call = call

    def recover(self):
        self.vm.recover_failed_msi_job_locked('docker', self.env)

    def test_recover_exact_failed_job(self):
        self.recover()
        self.assertEqual(self.calls, [('container','inspect',self.cid),('rm','-f',self.cid)])

    def test_no_completed_failure_no_cleanup(self):
        self.log.write_text(self.log_text.split('[CinterForgeTerminal] FAIL:')[0])
        self.recover(); self.assertEqual(self.calls, [])

    def test_no_timeout_no_cleanup(self):
        self.log.write_text(self.log_text.replace('1200s', '12s'))
        self.recover(); self.assertEqual(self.calls, [])

    def test_unrelated_command_not_removed(self):
        self.info['Config']['Cmd'] = ['sleep','9999']
        self.recover(); self.assertEqual(self.calls, [('container','inspect',self.cid)])

    def test_different_builds_not_removed(self):
        self.info['Mounts'][0]['Source'] += '-other'
        self.recover(); self.assertEqual(self.calls, [('container','inspect',self.cid)])

    def test_live_native_owner_not_removed(self):
        self.vm.native_owner_active = lambda env: True
        self.recover(); self.assertEqual(self.calls, [])

    def test_live_publisher_lock_not_removed(self):
        import fcntl
        with self.lock.open('r+b') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
            self.recover(); self.assertEqual(self.calls, [])

    def test_other_jobs_not_removed(self):
        self.log.write_text(self.log_text.replace('|Up 20 minutes','|Up 20 minutes\n'+'b'*64+'|other|other-image|Up 10 minutes'))
        # Only the proven failed job may be reclaimed; a second job must
        # remain untouched and the normal drain check will detect it.
        self.recover(); self.assertNotIn(('rm','-f','b'*64),self.calls)


if __name__=='__main__': unittest.main()

"""Offline MSI media and publication regression tests (no native tools required)."""
import ctypes
import ctypes.util
import hashlib
import json
import os
from pathlib import Path
import subprocess
import struct
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET
from zipfile import ZipFile

from host.windows import msi_cabinets as cab, msi_installer as msi, windows_environment as env
from host.lifecycle import target_publish as tp, unpacked_release as release


def sha(data):
    return hashlib.sha256(data).hexdigest()


class OfflineMediaTests(unittest.TestCase):
    def test_release_scale_media_plan(self):
        sizes = {f'Builds/Runtime/{i//1000:03}/{i:06}.bin': 132087 for i in range(84878)}
        plan = cab.plan_media(sizes)
        groups = {}
        for name, disk in plan.items():
            count, total = groups.get(disk, (0, 0))
            groups[disk] = count + 1, total + sizes[name]
        self.assertEqual(len(plan), 84878)
        self.assertGreater(len(groups), 20)
        self.assertTrue(all(n <= cab.CAB_FILES and b <= cab.CAB_BYTES for n,b in groups.values()))

    def test_reject_ambiguous_paths(self):
        for names in [('a/b', 'A/c'), ('a', 'a/b'), ('../a',), ('a/CON.txt',), ('a/x.',)]:
            with self.subTest(names=names), self.assertRaises(RuntimeError):
                cab.plan_media(dict.fromkeys(names, 1))

    def test_feature_and_disk_partition(self):
        names = {f'dir/f{i:04}.txt': Path(f'/source/{i}.txt') for i in range(2501)}
        media = cab.plan_media(dict.fromkeys(names, 10), max_files=700)
        root = ET.fromstring(msi._document(names, release='2026.11.0', smoke=True, media=media))
        ns = {'w': msi.NS}
        self.assertEqual(len(root.findall('.//w:Media', ns)), 4)
        features = root.findall('.//w:Feature', ns)
        self.assertEqual([len(f.findall('w:ComponentRef', ns)) for f in features], [1000,1000,501])
        actual = {f.attrib['Id']: int(f.attrib['DiskId']) for f in root.findall('.//w:File', ns)}
        self.assertEqual(actual, {cab.file_id(k): v for k,v in media.items()})

    def _fixture(self, root):
        data = {'a.txt': b'hello' * 15000, 'b.bin': os.urandom(70001), 'c.txt': b'', 'd.txt': b'bye'*900}
        entries = []
        for name, body in data.items():
            source = root / name; source.write_bytes(body)
            entries.append((cab.file_id(name), source, len(body), sha(body)))
        return data, entries

    def test_roundtrip_and_corruption(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); data, entries = self._fixture(root); path = root/'test.cab'
            receipt = cab.write_cabinet(path, entries)
            self.assertEqual(receipt['sha256'], sha(path.read_bytes()))
            cab.verify_cabinet(path, entries)
            raw = bytearray(path.read_bytes()); raw[-2] ^= 128; path.write_bytes(raw)
            with self.assertRaises(Exception): cab.verify_cabinet(path, entries)

    def test_cfdata_checksum_known_vectors(self):
        # LE 32-bit words, with the last 1–3 bytes packed MSB-first.
        # Include both size fields in every expected value.
        for data, expected in [(b'\x01\x02\x03\x04', 0x04030201),
                               (b'\x01\x02\x03\x04\x05', 0x04030204),
                               (b'\x01\x02\x03\x04\x05\x06', 0x04030707),
                               (b'\x01\x02\x03\x04\x05\x06\x07', 0x04060406)]:
            with self.subTest(data=data):
                self.assertEqual(cab._block_checksum(data, 0x1234),
                                 expected ^ (0x1234 << 16) ^ len(data))

    def test_written_cfdata_matches_independent_checksum_and_rejects_zero(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); _, entries = self._fixture(root); path = root/'test.cab'
            cab.write_cabinet(path, entries)
            raw = bytearray(path.read_bytes())
            start, blocks, _ = cab.FOLDER.unpack_from(raw, cab.HEADER.size)
            pos = start
            self.assertGreater(blocks, 1)
            for _ in range(blocks):
                checksum, compressed, size = struct.unpack_from('<IHH', raw, pos)
                data = raw[pos+8:pos+8+compressed]
                # Independent byte-wise reference, not the producer helper.
                parity = compressed ^ (size << 16)
                for index in range(0, len(data), 4):
                    chunk = data[index:index+4]
                    parity ^= int.from_bytes(chunk, 'little' if len(chunk) == 4 else 'big')
                self.assertEqual(checksum, parity)
                pos += 8 + compressed
            self.assertEqual(pos, len(raw))
            # Reproduce Increment 9's zero-checksum CAB without changing payload.
            self.assertNotEqual(struct.unpack_from('<I', raw, start)[0], 0)
            struct.pack_into('<I', raw, start, 0)
            path.write_bytes(raw)
            with self.assertRaisesRegex(RuntimeError, 'CFDATA checksum mismatch'):
                cab.verify_cabinet(path, entries)

    def test_changed_source_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d); _, entries = self._fixture(root); path = root/'test.cab'
            entries[0][1].write_bytes(b'changed')
            with self.assertRaisesRegex(RuntimeError, 'changed after Build'):
                cab.write_cabinet(path, entries)
            self.assertFalse(path.exists())

    @unittest.skipUnless(ctypes.util.find_library('archive'), 'independent libarchive not installed')
    def test_independent_cab_extraction(self):
        lib = ctypes.CDLL(ctypes.util.find_library('archive'))
        P = ctypes.c_void_p
        for name, result, args in [('archive_read_new', P, []), ('archive_read_support_format_cab', ctypes.c_int,[P]), ('archive_read_open_filename',ctypes.c_int,[P,ctypes.c_char_p,ctypes.c_size_t]), ('archive_read_next_header',ctypes.c_int,[P,ctypes.POINTER(P)]),('archive_entry_pathname',ctypes.c_char_p,[P]),('archive_read_data',ctypes.c_ssize_t,[P,P,ctypes.c_size_t]),('archive_read_free',ctypes.c_int,[P]),('archive_error_string',ctypes.c_char_p,[P])]:
            fn=getattr(lib,name);fn.restype=result;fn.argtypes=args
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); data,entries=self._fixture(root); path=root/'test.cab'; cab.write_cabinet(path,entries)
            reader=lib.archive_read_new(); found={}
            try:
                self.assertEqual(lib.archive_read_support_format_cab(reader),0)
                self.assertEqual(lib.archive_read_open_filename(reader,os.fsencode(path),10240),0)
                entry=P();buf=ctypes.create_string_buffer(65536)
                while True:
                    rc=lib.archive_read_next_header(reader,ctypes.byref(entry))
                    if rc==1: break
                    self.assertEqual(rc,0,lib.archive_error_string(reader))
                    name=lib.archive_entry_pathname(entry).decode(); body=bytearray()
                    while True:
                        n=lib.archive_read_data(reader,buf,len(buf))
                        self.assertGreaterEqual(n,0,lib.archive_error_string(reader))
                        if not n: break
                        body.extend(buf.raw[:n])
                    found[name]=bytes(body)
                self.assertEqual(found,{cab.file_id(k):v for k,v in data.items()})
            finally: lib.archive_read_free(reader)

    def test_compiled_media_order_and_coverage(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); sources={k:root/k for k in ('a','b','c')}
            for k,p in sources.items(): p.write_bytes(k.encode())
            rows=[{'File':cab.file_id(k),'Sequence':str(i),'FileSize':'1','FileName':k,'Component_':'C'+cab.file_id(k)[1:]} for i,k in enumerate(('b','a','c'),1)]
            tables={'File':rows[::-1], 'Media':[{'DiskId':'1','LastSequence':'2','Cabinet':'cf000001.cab'},{'DiskId':'2','LastSequence':'3','Cabinet':'cf000002.cab'}], 'FeatureComponents':[{'Feature_':'MainFeature','Component_':row['Component_']} for row in rows]}
            with patch.object(msi,'_msi_table',side_effect=lambda *a,name,**kw:tables[name]):
                groups=msi._compiled_media(None,root/'test.msi',cwd=root,sources=sources,hashes={k:sha(k.encode()) for k in sources},media={'a':1,'b':1,'c':2})
                self.assertEqual([x[1].name for x in groups['cf000001.cab']],['b','a'])
                tables['Media'][0]['LastSequence']='1'
                with self.assertRaises(RuntimeError): msi._compiled_media(None,root/'test.msi',cwd=root,sources=sources,hashes={k:sha(k.encode()) for k in sources},media={'a':1,'b':1,'c':2})

    def test_complete_bundle_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/tp.MSI_NAME;db.write_bytes(b'database'); media=root/'cf000001.cab';media.write_bytes(b'cabinet')
            rec={'sha256':sha(db.read_bytes()),'bytes':db.stat().st_size,'cabinets':{media.name:{'sha256':sha(media.read_bytes()),'bytes':media.stat().st_size}}}
            dest=root/'output'; tp.seal_msi_bundle(dest,db,rec)
            bundle=dest/tp.MSI_ZIP_NAME
            self.assertTrue(tp._zip_contains_msi(bundle,sha256=rec['sha256'],size=rec['bytes'],cabinets=rec['cabinets']))
            with ZipFile(bundle,'a') as z:z.writestr('extra','x')
            self.assertFalse(tp._zip_contains_msi(bundle,sha256=rec['sha256'],size=rec['bytes'],cabinets=rec['cabinets']))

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
                media = root / 'cf000001.cab'
                media.write_bytes(b'cabinet fixture')
                rec = {'filename': db.name, 'release': version, 'sha256': sha(db.read_bytes()),
                       'bytes': db.stat().st_size, 'cabinets': {
                           media.name: {'sha256': sha(media.read_bytes()), 'bytes': media.stat().st_size}}}
                bundle = tp.seal_msi_bundle(root, db, rec)
                return {**rec, 'bundle_bytes': bundle['bytes'], 'bundle_sha256': bundle['sha256']}
            # Prepare via the actual producer and use real Linux/Windows ZIP
            # and installer bundle verification; native compiler/DMG and R2 are doubles.
            with patch.object(release, '_load', return_value={'targets': entries}), \
                 patch.object(release, '_check_mac_topology'), \
                 patch.object(msi, 'preflight_media'), patch.object(msi, 'publish', side_effect=create_msi), \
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
            with patch.object(release,'_up',return_value=up),patch.object(release,'_load',return_value=receipt),patch.object(msi,'preflight_media'),patch.object(msi,'publish',side_effect=RuntimeError('compiler failed')):
                for _ in range(2):
                    with self.assertRaisesRegex(RuntimeError,'compiler failed'):release.prepare_publish_packages(builds)
                self.assertEqual(calls,['linux','win'])
                root=builds/'Applications/CinterForgeTerminal/Distribution'
                self.assertFalse((root/'four-artifacts.json').exists())
                self.assertEqual(set(json.loads((root/'four-artifacts-checkpoint.json').read_text())['artifacts']),{'linux','win'})



def _metadata_seed():
    # The columns match the exported wixl 0.106 seed database; no native tools
    # are needed to test the metadata planner. Real database import/extraction
    # is a separate Test lifecycle gate on both pinned backends.
    return {
        'Directory': [{'Directory':'INSTALLDIR','Directory_Parent':'CinterForgeDir','DefaultDir':'CinterForge Terminal'}],
        'Component': [{'Component':'Seed','ComponentId':'{seed}','Directory_':'INSTALLDIR',
                       'Attributes':'256','Condition':'','KeyPath':'SeedFile'}],
        'Feature': [{'Feature':'MainFeature','Feature_Parent':'','Title':'CinterForge Terminal',
                     'Description':'','Display':'2','Level':'1','Directory_':'','Attributes':'0'}],
        'FeatureComponents': [{'Feature_':'MainFeature','Component_':'Seed'}],
        'File': [{'File':'SeedFile','Component_':'Seed','FileName':'Seed.bin','FileSize':'1',
                  'Version':'','Language':'','Attributes':'512','Sequence':'1'}],
        'Media': [{'DiskId':'1','LastSequence':'1','DiskPrompt':'','Cabinet':'cf000001.cab','VolumeLabel':'','Source':''}],
        'MsiFileHash': [{'File_':'SeedFile','Options':'0','HashPart1':'1','HashPart2':'2','HashPart3':'3','HashPart4':'4'}],
        'Shortcut': [{'Shortcut':'CinterForgeTerminalStartMenu','Directory_':'ProgramMenuFolder',
                      'Component_':'C'+cab.file_id('CinterForge Terminal.exe')[1:], 'Target':'MainFeature'}],
    }


class MSIExternalTableTests(unittest.TestCase):
    def test_release_scale_metadata_keeps_all_84878_files_and_wide_sequences(self):
        from collections import Counter
        names = {f'Builds/Runtime/{i//1000:03}/{i:06}.bin': Path('not-read') for i in range(84875)}
        names.update({name: Path('not-read') for name in ('CinterForge Terminal.exe','README.md','Terminal.cmd')})
        plan = cab.plan_media(dict.fromkeys(names, 132087))
        rows = msi._payload_metadata(names, media=plan, smoke=False, seed=_metadata_seed(),
                                     describe=lambda rel, path: (132087,(1,-2,3,-4)))
        self.assertEqual(len(rows['File']), 84878)
        self.assertEqual({row['File'] for row in rows['File']}, {cab.file_id(k) for k in names})
        self.assertEqual(len(rows['Component']), 84878)
        self.assertEqual(len(rows['MsiFileHash']), 84878)
        self.assertEqual(rows['File'][-1]['Sequence'], '84878')
        self.assertEqual(rows['Media'][-1]['LastSequence'], '84878')
        counts = Counter(row['Feature_'] for row in rows['FeatureComponents'])
        self.assertEqual(sum(counts.values()), 84878)
        self.assertLessEqual(max(counts.values()), cab.FEATURE_COMPONENTS)
        self.assertTrue(all(row['Attributes']=='2' for row in rows['Feature'][1:]))
        owner = next(row['Feature_'] for row in rows['FeatureComponents']
                     if row['Component_'] == 'C'+cab.file_id('CinterForge Terminal.exe')[1:])
        self.assertEqual(rows['Shortcut'][0]['Target'], owner)
        self.assertNotEqual(owner, 'MainFeature')
        self.assertTrue(all(len(row['Cabinet'].split('.')[0]) == 8 for row in rows['Media']))

    def test_metadata_hash_uses_real_input_and_rejects_changed_sha(self):
        import struct
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'a'; p.write_bytes(b'original payload')
            size, words=msi._describe_msi_file(p,sha(p.read_bytes()))
            self.assertEqual(size,len(b'original payload'))
            self.assertEqual(words,struct.unpack('<4i',hashlib.md5(p.read_bytes()).digest()))
            with self.assertRaisesRegex(RuntimeError,'changed after Build'):
                msi._describe_msi_file(p,'0'*64)

    def test_multi_disk_wixl_invocation_is_rejected(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with self.assertRaisesRegex(RuntimeError,'accepts only disk 1'):
                msi._compile(root,None,work=root,sources={'a':root/'a','b':root/'b'},
                             release='2026.11.0',smoke=True,media={'a':1,'b':2},_seed_only=True)

    def test_imports_all_tables_and_rejects_missing_roundtrip_rows(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); sources={k:root/k for k in ('a.txt','b.bin')}
            for k,p in sources.items():p.write_bytes(k.encode())
            hashes={k:sha(p.read_bytes()) for k,p in sources.items()}; media={'a.txt':1,'b.bin':2}
            seed=_metadata_seed(); seed.pop('Shortcut'); headers={}
            for n,rows in seed.items():
                fields=list(rows[0]); keys=fields[:2] if n=='FeatureComponents' else fields[:1]
                types=['i4' if k in ('Sequence','LastSequence') else 'S72' for k in fields]
                headers[n]=('\t'.join(fields),'\t'.join(types),'\t'.join([n,*keys]))
            imported={}; truncate=False
            def compile_seed(*args,**kwargs):
                self.assertTrue(kwargs['_seed_only']); self.assertEqual(set(kwargs['media'].values()),{1})
                self.assertEqual(len(kwargs['sources']),1)
                msi_path=root/'InstallerSmoke.msi'; msi_path.write_bytes(b'seed'); return msi_path
            def read_table(*args,name,**kwargs):
                rows=imported.get(name,seed[name])
                if truncate and name=='File' and name in imported:rows=rows[:-1]
                return headers[name],rows
            def import_tables(cross,name,command,**kwargs):
                self.assertEqual(command[0],'msibuild'); self.assertEqual(command[2],'-i')
                for path in map(Path,command[3:]):
                    lines=path.read_text().splitlines(); fields=lines[0].split('\t')
                    imported[path.stem]=[dict(zip(fields,line.split('\t'))) for line in lines[3:]]
            cross=SimpleNamespace(provider='host',path=str)
            with patch.object(msi,'_compile',side_effect=compile_seed),patch.object(msi,'_msi_idt',side_effect=read_table),patch.object(msi,'_run',side_effect=import_tables):
                msi._compile_external(root,cross,work=root,sources=sources,release='2026.11.0',smoke=True,
                                      media=media,expected_hashes=hashes)
                self.assertEqual(len(imported['File']),2); self.assertEqual(len(imported['Media']),2)
                self.assertEqual(set(imported),set(seed)); imported.clear(); truncate=True
                with self.assertRaisesRegex(RuntimeError,'File table import differs'):
                    msi._compile_external(root,cross,work=root,sources=sources,release='2026.11.0',smoke=True,
                                          media=media,expected_hashes=hashes)

    def test_idt_preserves_trailing_null_columns_and_rejects_invalid_values(self):
        header=('File\tFileSize\tLanguage','s72\ti4\tS20','File\tFile')
        rows=[{'File':'F000','FileSize':'5','Language':''}]
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'File.idt';msi._write_idt(p,header,rows)
            self.assertTrue(p.read_bytes().endswith(b'F000\t5\t\r\n'))
            with patch.object(msi,'_run',return_value=p.read_text()):
                self.assertEqual(msi._msi_idt(SimpleNamespace(path=str),p,cwd=p.parent,name='File'),(header,rows))
            rows[0]['Language']='bad\tvalue'
            with self.assertRaisesRegex(RuntimeError,'control character'):
                msi._write_idt(p,header,rows)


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

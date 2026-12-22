"""Offline MSI media and publication regression tests (no native tools required)."""
import ctypes
import ctypes.util
import hashlib
import json
import os
from pathlib import Path
import subprocess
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
            tables={'File':rows[::-1], 'Media':[{'DiskId':'1','LastSequence':'2','Cabinet':'payload-001.cab'},{'DiskId':'2','LastSequence':'3','Cabinet':'payload-002.cab'}], 'FeatureComponents':[{'Feature_':'MainFeature','Component_':row['Component_']} for row in rows]}
            with patch.object(msi,'_msi_table',side_effect=lambda *a,name,**kw:tables[name]):
                groups=msi._compiled_media(None,root/'test.msi',cwd=root,sources=sources,hashes={k:sha(k.encode()) for k in sources},media={'a':1,'b':1,'c':2})
                self.assertEqual([x[1].name for x in groups['payload-001.cab']],['b','a'])
                tables['Media'][0]['LastSequence']='1'
                with self.assertRaises(RuntimeError): msi._compiled_media(None,root/'test.msi',cwd=root,sources=sources,hashes={k:sha(k.encode()) for k in sources},media={'a':1,'b':1,'c':2})

    def test_complete_bundle_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d); db=root/tp.MSI_NAME;db.write_bytes(b'database'); media=root/'payload-001.cab';media.write_bytes(b'cabinet')
            rec={'sha256':sha(db.read_bytes()),'bytes':db.stat().st_size,'cabinets':{media.name:{'sha256':sha(media.read_bytes()),'bytes':media.stat().st_size}}}
            dest=root/'output'; tp.seal_msi_bundle(dest,db,rec)
            bundle=dest/tp.MSI_ZIP_NAME
            self.assertTrue(tp._zip_contains_msi(bundle,sha256=rec['sha256'],size=rec['bytes'],cabinets=rec['cabinets']))
            with ZipFile(bundle,'a') as z:z.writestr('extra','x')
            self.assertFalse(tp._zip_contains_msi(bundle,sha256=rec['sha256'],size=rec['bytes'],cabinets=rec['cabinets']))

    def test_full_idt_output(self):
        result=env._run([sys.executable,'-c',"print('header'); print('x'*2200000)"],quiet=True,full_output=True)
        self.assertTrue(result.stdout.startswith('header\n')); self.assertGreater(len(result.stdout),2200000)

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

if __name__=='__main__': unittest.main()

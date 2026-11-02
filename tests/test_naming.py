import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
helper = runpy.run_path(str(ROOT / 'product/code-swarm-name-helper'))
fleet = runpy.run_path(str(ROOT / 'fleet/server.py'))

class NamingTests(unittest.TestCase):
    def test_names_and_normalization(self):
        for name in ('Office Mini', 'Atlas', "Chris's Worker", 'Bureau Étage 2'):
            self.assertEqual(helper['validate_name'](' ' + name + ' '), name)
        self.assertEqual(helper['validate_name']('Cafe\u0301'), 'Café')
        for name in ('', ' ', '---', 'x'*49, 'a\nb', 'a\tb', '<script>', 'x\u202ey', '/etc/hosts', None):
            with self.subTest(name=name), self.assertRaises(ValueError): helper['validate_name'](name)
    def test_persistence_and_invalid_write_preserves_name(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/'etc/code-swarm/computer-name'
            with patch.dict(helper['save_name'].__globals__, NAME_FILE=path):
                self.assertEqual(helper['read_name'](), '')
                helper['save_name']('Office Mini')
                self.assertEqual(helper['read_name'](), 'Office Mini')
                self.assertEqual(path.stat().st_mode & 0o777, 0o644)
                with self.assertRaises(ValueError): helper['save_name']('x\ny')
                self.assertEqual(helper['read_name'](), 'Office Mini')
                helper['save_name']('Atlas')
                self.assertEqual(helper['read_name'](), 'Atlas')
                self.assertEqual(list(path.parent.iterdir()), [path])
    def test_atomic_failure_preserves_previous_name(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/'computer-name'; path.write_text('Atlas\n')
            with patch.dict(helper['save_name'].__globals__, NAME_FILE=path), patch('os.replace', side_effect=OSError('disk error')):
                with self.assertRaises(OSError): helper['save_name']('Office Mini')
                self.assertEqual(path.read_text(), 'Atlas\n')
                self.assertEqual(list(path.parent.iterdir()), [path])
    def test_fleet_keeps_identity_and_address_after_rename(self):
        host='worker.example.ts.net'
        peer=dict(ID='stable-id', DNSName=host, HostName='swarm-example', Online=True)
        config={host:dict(status_url='https://'+host+'/code-swarm-status',desktop_url='https://'+host+'/vnc.html')}
        data=dict(schema=1,observed_at=1000,computer_name='Office Mini')
        def probe(*args): return 200,json.dumps(data).encode()
        first=fleet['peer_row'](peer,config,probe,1000)
        data['computer_name']='Atlas'
        second=fleet['peer_row'](peer,config,probe,1000)
        self.assertEqual(first['name'],'Office Mini');self.assertEqual(second['name'],'Atlas')
        self.assertEqual(first['id'],second['id']);self.assertEqual(first['hostname'],second['hostname'])
        for bad in ('<script>', 'x\ny', 'x'*49, None):
            data['computer_name']=bad
            self.assertEqual(fleet['peer_row'](peer,config,probe,1000)['name'],'swarm-example')
        data.update(computer_name='Atlas',observed_at=1)
        self.assertEqual(fleet['peer_row'](peer,config,probe,1000)['name'],'swarm-example')

if __name__=='__main__':unittest.main()

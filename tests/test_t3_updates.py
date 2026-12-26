"""Stable release integration, using only synthetic metadata and archives."""
import hashlib
import io
import json
from pathlib import Path
import runpy
import shutil
import sys
import tarfile
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
with patch.object(sys, 'path', [str(ROOT / 'product'), *sys.path]):
    import codeswarm_t3 as t3
    updater = runpy.run_path(str(ROOT / 'product/code-swarm-update-tools'))
tools = runpy.run_path(str(ROOT / 'scripts/toolchain.py'))
management = runpy.run_path(str(ROOT / 'scripts/configure-management.py'))
NOTICE = b'Synthetic notice'


def response(url, data):
    stream = io.BytesIO(data)
    stream.geturl = lambda: url
    return stream


class T3Tests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.archive = self.root / 'fixture.tar.gz'
        with tarfile.open(self.archive, 'w:gz') as tar:
            for member in ['t3-linux-x64/t3', 't3-linux-x64/lib/example']:
                entry = tarfile.TarInfo(member)
                entry.size = 3
                tar.addfile(entry, io.BytesIO(b'new'))
        self.release = t3.archive_input('v1.2.10', tools['digest'](self.archive))
        self.asset = dict(name=self.release['file'], state='uploaded',
                          browser_download_url=self.release['url'], digest='sha256:' + self.release['sha256'])
        self.data = dict(tag_name='v1.2.10', draft=False, prerelease=False, assets=[self.asset])
        self.manifest = json.loads((ROOT / 'config/toolchain.json').read_text())
        self.manifest['inputs'] = [i for i in self.manifest['inputs'] if i['name'] in ('t3', 't3-license')]
        self.manifest['inputs'][1]['sha256'] = hashlib.sha256(NOTICE).hexdigest()
        network = patch('urllib.request.urlopen', side_effect=self.request)
        self.network = network.start()
        self.addCleanup(network.stop)

    def request(self, request, **kwargs):
        if isinstance(request, str):
            self.assertEqual(request, t3.LICENSE.format('v1.2.10'))
            return response(request, NOTICE)
        self.assertEqual(request.full_url, t3.LATEST)
        return response(t3.LATEST, json.dumps(self.data).encode())

    def test_reject_unpublished_ambiguous_or_unverified_metadata(self):
        self.assertEqual(t3.latest(), self.release)
        for change in [dict(draft=True), dict(prerelease=True), dict(tag_name='v1.2.10-beta'),
                       dict(assets=[]), dict(assets=[self.asset]*2)]:
            with patch.dict(self.data, change), self.assertRaises(ValueError):
                t3.latest()
        for change in [dict(state='open'), dict(digest=None), dict(digest='sha256:bad'),
                       dict(browser_download_url='https://github.com/other/repo')]:
            with patch.dict(self.asset, change), self.assertRaises(ValueError):
                t3.latest()

    def source(self):
        for name in ('builder/recipe.py', 'product/codeswarm_t3.py'):
            (self.root / name).parent.mkdir()
            shutil.copy(ROOT / name, self.root / name)
        (self.root / 'config').mkdir()
        (self.root / 'config/toolchain.json').write_text(json.dumps(self.manifest))

    def test_fetch_resolves_once_stage_is_offline_and_failed_refresh_invalidates_lock(self):
        self.source()
        cache = self.root / 'cache'
        cache.mkdir()
        shutil.copy(self.archive, cache / self.release['file'])
        (cache / 't3-license.txt').write_bytes(NOTICE)
        with patch('subprocess.run', side_effect=AssertionError('unexpected download')):
            tools['fetch'](self.root, cache)
        build = self.root / 'build'
        tools['stage'](self.root, build)
        self.network.assert_called_once()
        image = build / 'config/includes.chroot'
        archive, notice = json.loads((image / 'usr/share/code-swarm/toolchain.json').read_text())['inputs']
        self.assertEqual(archive, self.release)
        self.assertEqual(notice['version'], archive['version'])
        self.assertEqual(notice['url'], t3.LICENSE.format(archive['version']))
        self.assertEqual((image / 'usr/local/bin/t3').readlink().name, 't3')
        management['configure'](ROOT, build)
        self.assertTrue((image / 'etc/systemd/system/timers.target.wants/code-swarm-t3-update.timer').is_symlink())
        self.data['draft'] = True
        with self.assertRaises(ValueError):
            tools['fetch'](self.root, cache)
        with self.assertRaisesRegex(RuntimeError, 'fetch'):
            tools['stage'](self.root, self.root / 'second-build')

    def test_no_t3_means_no_lookup_install_or_timer(self):
        self.source()
        (self.root / 'config/workflow.json').write_text('{"schema":1,"tools":[],"startup":"none"}')
        tools['fetch'](self.root, self.root / 'cache')
        tools['stage'](self.root, self.root / 'build')
        management['configure'](ROOT, self.root / 'build')
        self.assertFalse((self.root / 'build/config/includes.chroot/etc/systemd/system/timers.target.wants/code-swarm-t3-update.timer').is_symlink())
        self.assertIn('skipped', updater['sync_t3'](self.root))
        self.network.assert_not_called()

    def install(self, version='v1.2.9'):
        self.manifest['inputs'][0].update(t3.archive_input(version, '0'*64))
        path = self.root / 'usr/share/code-swarm/toolchain.json'
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps(self.manifest))
        exe = self.root / 'opt/code-swarm/tools/t3/old/t3'
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b'old')
        link = self.root / 'usr/local/bin/t3'
        link.parent.mkdir(parents=True)
        link.symlink_to(exe)
        return link

    def test_update_installs_full_tree_once_and_preserves_original(self):
        link = self.install()
        old = link.resolve()
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value = self.archive.open('rb')
            self.assertTrue(updater['sync_t3'](self.root)['ok'])
            self.assertEqual(updater['sync_t3'](self.root), {'current': 'v1.2.10'})
            opener.return_value.open.assert_called_once_with(self.release['url'], timeout=60)
        self.assertEqual(link.read_bytes(), b'new')
        self.assertEqual((link.resolve().parent / 'lib/example').read_bytes(), b'new')
        self.assertEqual(old.read_bytes(), b'old')
        current, path = updater['load_manifest'](self.root)
        self.assertEqual(current['inputs'][0]['version'], 'v1.2.10')
        self.assertEqual(json.loads(path.read_text()), self.manifest)

    def test_bad_download_or_license_keeps_old_link(self):
        link = self.install()
        with patch('urllib.request.build_opener') as opener:
            opener.return_value.open.return_value = io.BytesIO(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'SHA-256 mismatch'):
                updater['sync_t3'](self.root)
        changed = response(t3.LICENSE.format('v1.2.10'), b'changed')
        with patch('urllib.request.urlopen', return_value=changed), \
             patch.object(t3, 'latest', return_value=self.release):
            with self.assertRaisesRegex(ValueError, 'license'):
                updater['sync_t3'](self.root)
        self.assertEqual(link.read_bytes(), b'old')

    def test_republished_release_and_downgrade_refused(self):
        link = self.install('v1.2.10')
        with self.assertRaisesRegex(ValueError, 'checksum changed'):
            updater['sync_t3'](self.root)
        with patch.object(t3, 'latest', return_value=t3.archive_input('v1.2.9', '1'*64)):
            with self.assertRaisesRegex(ValueError, 'downgrade'):
                updater['sync_t3'](self.root)
        self.assertEqual(link.read_bytes(), b'old')

    def test_unmanaged_and_unknown_installs_are_preserved(self):
        link = self.install()
        for path in ('owner/t3', 'opt/code-swarm/tools/t3-legacy/bin/t3'):
            local = self.root / path
            local.parent.mkdir(parents=True)
            local.write_bytes(b'local')
            link.unlink()
            link.symlink_to(local)
            self.assertIn('skipped', updater['sync_t3'](self.root))
            self.assertEqual(link.read_bytes(), b'local')
        self.network.assert_not_called()

    def test_cleanup_keeps_live_previous_current_and_manual_trees(self):
        previous, current, live, old, manual = [
            self.root / ('t3-v' + s) for s in ('previous', 'current', 'live', 'old', 'manual')]
        for tree in (previous, current, live, old, manual):
            tree.mkdir()
            (tree / '.codeswarm-t3.json').write_text(json.dumps({'automatic': tree != manual}))
        proc = self.root / 'proc'
        (proc / 'self').mkdir(parents=True)
        (proc / 'self/exe').touch()
        (proc / '1').mkdir()
        (proc / '1/exe').symlink_to(live / 't3')
        updater['prune_t3'](previous, current, proc)
        self.assertFalse(old.exists())
        self.assertTrue(all(tree.is_dir() for tree in (previous, current, live, manual)))

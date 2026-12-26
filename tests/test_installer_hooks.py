"""Exercise the shipped installer command with isolated injected hook failures."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
PREFIX = 'd-i preseed/late_command string '
CONFIG = ROOT / 'config/installer-only/code-swarm.cfg'

class InstallerHookTests(unittest.TestCase):
    def run_chain(self, first_status, second_status=0):
        lines = CONFIG.read_text().splitlines()
        commands = [line[len(PREFIX):] for line in lines if line.startswith(PREFIX)]
        self.assertEqual(len(commands), 1)
        with tempfile.TemporaryDirectory(prefix='r6-installer-hooks-') as temp:
            directory = Path(temp)
            (directory / 'code-swarm-hostname.sh').write_text(
                'echo first >> "$HOOK_LOG"\nexit ' + str(first_status) + '\n')
            (directory / 'code-swarm-admin.sh').write_text(
                'echo second >> "$HOOK_LOG"\n'
                + ('touch "$SUCCESS_MARKER"\n' if second_status == 0 else '')
                + 'exit ' + str(second_status) + '\n')
            env = dict(os.environ, HOOK_LOG=str(directory / 'calls'),
                       SUCCESS_MARKER=str(directory / 'success'))
            # Only relocate the ISO-mounted hooks; retain the release shell syntax.
            command = commands[0].replace('/cdrom/', temp + '/')
            result = subprocess.run(['/bin/sh', '-c', command], env=env,
                                    capture_output=True, text=True)
            return result.returncode, (directory / 'calls').read_text().splitlines(), (directory / 'success').exists()

    def test_first_hook_failure_is_nonzero_and_admin_never_runs(self):
        self.assertEqual(self.run_chain(47), (47, ['first'], False))

    def test_admin_failure_is_nonzero_without_success_marker(self):
        self.assertEqual(self.run_chain(0, 48), (48, ['first', 'second'], False))

    def test_success_runs_both_hooks_and_creates_marker(self):
        self.assertEqual(self.run_chain(0), (0, ['first', 'second'], True))



class UnattendedInstallTests(unittest.TestCase):
    """Exercise shipped shell decisions on ordinary files. Never invoke partman."""
    def simulate(self, disks, *, bus='pci/ata1/host0', removable='0', card='SD',
                 opt_in=True, bundle=True, second=None):
        import io
        import json
        import tarfile
        import shutil
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            if bundle:
                data = json.dumps(dict(username='alice', password_hash='$6$synthetic$example',
                                       unattended_single_disk=opt_in), indent=2).encode()
                with tarfile.open(root / 'test.tar', 'w') as tar:
                    member = tarfile.TarInfo('identity.json')
                    member.size = len(data)
                    tar.addfile(member, io.BytesIO(data))
            for dev in disks:
                name = dev.split('/')[-1]
                (root / 'dev').mkdir(exist_ok=True)
                (root / 'dev' / name).touch()
                path = root / bus / name
                (path / 'device').mkdir(parents=True, exist_ok=True)
                (path / 'device/type').write_text(card)
                (path / 'removable').write_text(removable)
                (path / 'ro').write_text('0')
                (path / 'dev').write_text('8:0')
                (root / 'block').mkdir(exist_ok=True)
                (root / 'block' / name).symlink_to(path)
            hooks = CONFIG.parent
            early = (hooks / 'code-swarm-prepare.sh').read_text().split('# Personalized ISO')[1]
            early = early[early.index('BUNDLE='):]
            late = (hooks / 'code-swarm-disks.sh').read_text().split("info=''")[0]
            shell = r'''
set -eu
db_set() { printf 'SET %s %s\n' "$1" "$2"; }
db_fset() { :; }
logger() { :; }
list-devices() {
 if [ -f seen ]; then printf '%s\n' "$SECOND"; else touch seen; printf '%s\n' "$FIRST"; fi
}
''' + early + '\n' + late
            shell = (shell.replace('. /usr/share/debconf/confmodule', ':')
                     .replace('/cdrom/code-swarm-enrollment.tar', 'test.tar')
                     .replace('/run/code-swarm-single-disk', 'approved')
                     .replace('list-devices', 'list_devices')
                     .replace('/sys/class/block/', 'block/')
                     .replace('[ -b "$disk" ]', '[ -f ".$disk" ]'))
            cmd = ['busybox', 'sh'] if shutil.which('busybox') else ['/bin/sh']
            return subprocess.check_output(cmd, input=shell, cwd=root, text=True,
                                           env=dict(os.environ, FIRST='\n'.join(disks),
                                                    SECOND='\n'.join(disks if second is None else second)))

    def test_public_and_opt_out(self):
        self.assertEqual(self.simulate(['/dev/sda'], bundle=False), '')
        output = self.simulate(['/dev/sda'], opt_in=False)
        self.assertIn('SET passwd/user-password-crypted $6$synthetic$example', output)
        self.assertNotIn('partman', output)

    def test_internal_evidence_required_twice(self):
        for name, bus, card in [('sda', 'pci/ata1/host0', ''), ('nvme0n1', 'pci/nvme/nvme0', ''),
                                ('mmcblk0', 'pci/mmc_host/mmc0', 'MMC')]:
            with self.subTest(name=name):
                output = self.simulate(['/dev/' + name], bus=bus, card=card)
                self.assertIn('SET partman-auto/disk /dev/' + name, output)
                self.assertIn('SET partman/confirm true', output)

    def test_ambiguous_removable_and_changed_inventories_stay_interactive(self):
        for devices, options in [
            ([], {}), (['/dev/sda', '/dev/sdb'], {}), (['/dev/sda'], {'second': []}),
            (['/dev/sda'], {'removable': '1'}), (['/dev/sdb'], {'bus': 'pci/usb1/host0'}),
            (['/dev/mmcblk0'], {'bus': 'pci/mmc_host/mmc0'}), (['/dev/sda'], {'bus': 'unknown'}),
            (['/dev/nvme0n1'], {'bus': 'pci/usb2/nvme/nvme0'}),
        ]:
            with self.subTest(devices=devices, options=options):
                self.assertNotIn('partman', self.simulate(devices, **options))


if __name__ == '__main__':
    unittest.main()

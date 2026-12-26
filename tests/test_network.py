"""Offline network setup regression tests; no real adapters or credentials."""
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
network = runpy.run_path(str(ROOT / 'product/code-swarm-network'))

class NetworkTests(unittest.TestCase):
    def status(self, devices, radio='enabled'):
        with patch('subprocess.run', side_effect=[subprocess.CompletedProcess([], 0, devices), subprocess.CompletedProcess([], 0, radio)]):
            return network['read_status']()

    def test_no_ethernet_offers_wifi_not_false_online(self):
        message = self.status('ethernet:disconnected\nwifi:disconnected\n')
        self.assertIn('Choose a Wi-Fi network', message)
        self.assertIn('Wi-Fi adapter detected', message)
        self.assertIn('does not guarantee Internet', message)

    def test_missing_adapter_and_disabled_radio_are_actionable(self):
        self.assertIn('No Wi-Fi adapter detected', self.status('ethernet:connected\n'))
        self.assertIn('Ethernet connected.', self.status('ethernet:connected (externally)\n'))
        self.assertIn('Wi-Fi is turned off', self.status('wifi:unavailable\n', 'disabled'))
        self.assertIn('Wi-Fi connected', self.status('wifi:connected\n'))
        self.assertIn('Wi-Fi connected', self.status('wifi:connected (externally)\n'))

    def test_errors_are_not_reported_as_disconnected(self):
        with patch('subprocess.run', side_effect=OSError):
            self.assertIn('Could not read', network['read_status']())
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 10, '')):
            self.assertIn('service unavailable', network['read_status']())

    def test_credentials_belong_to_networkmanager(self):
        command = network['connection_command']()
        self.assertEqual(command[-1], 'nmtui-connect')
        self.assertNotIn('sudo', command)
        self.assertNotIn('password', command)
        self.assertNotIn('sh', command)

    def test_image_includes_authentication_and_firmware_offline(self):
        recipe = (ROOT / 'scripts/configure.py').read_text()
        for name in ('wpasupplicant', 'iw', 'rfkill', 'firmware-iwlwifi', 'firmware-realtek', 'firmware-atheros', 'firmware-ath9k-htc', 'firmware-brcm80211', 'firmware-mediatek', 'firmware-libertas', 'firmware-ti-connectivity', 'firmware-zd1211'):
            self.assertIn('\n' + name + '\n', recipe)
        self.assertIn('--firmware-binary true --firmware-chroot true', recipe)
        preseed = (ROOT / 'config/installer-only/code-swarm.cfg').read_text()
        self.assertIn('netcfg/target_network_config select nm_config', preseed)
        self.assertNotIn('netcfg/wireless_wpa ', preseed)

    def test_v2_progress_inserts_online_step_and_preserves_finished(self):
        import sys
        sys.path.insert(0, str(ROOT / 'product'))
        import codeswarm_setup as setup
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'setup.json'
            for old, new in enumerate((0, 1, 1, 1, 5)):
                path.write_text('{"version":2,"step":%d}' % old)
                self.assertEqual(setup.read_setup(path), new)

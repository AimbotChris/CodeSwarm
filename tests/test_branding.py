"""Check final installer/installed branding payload without running image builds."""
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
configure = runpy.run_path(str(ROOT / 'scripts/configure-branding.py'))['configure']

class BrandingTests(unittest.TestCase):
    def test_installer_overlay_and_installed_identity(self):
        def render(args, **kwargs):
            Path(args[-1]).write_bytes(b'synthetic png')
        with tempfile.TemporaryDirectory() as directory, patch('subprocess.run', side_effect=render):
            root = Path(directory)
            configure(ROOT, root)
            installer = root / 'config/includes.installer'
            self.assertIn('CodeSwarm', (installer / 'etc/gtk-2.0/gtkrc').read_text())
            self.assertTrue((installer / 'usr/share/graphics/logo_installer.png').exists())
            self.assertTrue((installer / 'usr/share/themes/CodeSwarm/gtk-2.0/gtkrc').exists())
            greeter = (root / 'config/includes.chroot/etc/lightdm/lightdm-gtk-greeter.conf.d/60-code-swarm.conf').read_text()
            self.assertIn('theme-name=CodeSwarm', greeter)
            self.assertNotIn('autologin', greeter)
            self.assertTrue((root / 'config/includes.binary/boot/grub/themes/codeswarm/theme.txt').exists())

    def test_graphical_default_and_explicit_text_recovery(self):
        for name in ('grub.cfg', 'isolinux.cfg'):
            menu = (ROOT / 'config/installer-only' / name).read_text()
            self.assertIn('/install/gtk/initrd.gz', menu)
            self.assertIn('DEBIAN_FRONTEND=gtk', menu)
            self.assertIn('debian-installer/theme=CodeSwarm', menu)
            self.assertIn('debian-installer/theme=dark', menu)
            self.assertIn('rescue/enable=true', menu)
            self.assertNotIn('partman-auto/disk', menu)
        preseed = (ROOT / 'config/installer-only/code-swarm.cfg').read_text()
        self.assertNotIn('partman/confirm boolean true', preseed)
        self.assertNotIn('passwd/user-password ', preseed)

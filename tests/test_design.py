"""Check CodeSwarm's documented tokens, UI entry points and offline asset delivery."""
import http.client
import http.server
from pathlib import Path
import re
import runpy
import tempfile
import threading
import unittest

ROOT = Path(__file__).resolve().parents[1]
SHARED = {'ui.css': 'text/css', 'lockup.svg': 'image/svg+xml', 'code-swarm-mark-dark.svg': 'image/svg+xml'}


def source(name):
    return (ROOT / name).read_text()


def luminance(color):
    channels = [int(color[i:i+2], 16) / 255 for i in (1, 3, 5)]
    linear = [v/12.92 if v <= .04045 else ((v+.055)/1.055)**2.4 for v in channels]
    return sum(c*w for c, w in zip(linear, (.2126, .7152, .0722)))


class DesignTests(unittest.TestCase):
    def test_palette_and_contrast(self):
        spec = source('DESIGN.md').split('colors:\n', 1)[1].split('typography:', 1)[0]
        colors = dict(re.findall(r'^  ([\w-]+): "(#[0-9a-f]{6})"$', spec, re.M))
        css = source('brand/ui.css')
        self.assertEqual(colors, dict(re.findall(r'--([\w-]+): (#[0-9a-f]{6});', css)))
        native = dict(re.findall(r"^(\w+) = '(#[0-9a-f]{6})'$", source('product/codeswarm_ui.py'), re.M))
        for name, token in [('BG', 'ground'), ('SURFACE', 'surface'), ('TEXT', 'ink'),
                            ('MUTED', 'muted'), ('BORDER', 'edge'), ('AMBER', 'amber'),
                            ('ON_AMBER', 'on-amber'), ('SELECTED', 'selected')]:
            self.assertEqual(native[name], colors[token])
        for path in ('config/branding/gtkrc', 'config/branding/gtk.css', 'config/branding/grub-theme.txt'):
            for token in ('ground', 'ink', 'amber'):
                self.assertIn(colors[token], source(path), path)

        def contrast(a, b):
            lo, hi = sorted(luminance(colors[k]) for k in (a, b))
            return (hi+.05)/(lo+.05)

        for surface in ('ground', 'surface', 'selected', 'on-amber'):
            for text in ('ink', 'muted', 'amber', 'warn', 'ok', 'danger'):
                self.assertGreaterEqual(contrast(surface, text), 4.5, (surface, text))
        for surface in ('amber', 'amber-hover', 'amber-pressed'):
            self.assertGreaterEqual(contrast(surface, 'on-amber'), 4.5)
        for surface in ('ground', 'surface', 'on-amber'):
            self.assertGreaterEqual(contrast(surface, 'edge'), 3)

    def test_shared_web_identity_and_local_layout_only(self):
        for directory in ('builder/ui', 'product/settings', 'product/desktop', 'fleet'):
            for path in (ROOT / directory).rglob('*.html'):
                markup = path.read_text()
                self.assertIn('ui.css', markup, path)
                self.assertIn('lockup.svg', markup, path)
                self.assertNotRegex(markup, r'Code Swarm|logo-dot|<style\b|(?:Autonomous|Unattended) Agent Mode')
            for path in (ROOT / directory).rglob('*.css'):
                self.assertNotRegex(path.read_text(), r'#[\da-fA-F]{3,8}\b|\b(?:rgba?|hsla?|oklch|linear-gradient)\(')
        for name in ('builder/ui/index.html', 'product/settings/index.html', 'product/code-swarm-agent-mode'):
            self.assertIn('unrestricted passwordless sudo', source(name), name)
        self.assertIn('DESIGN.md', source('AGENTS.md'))

    def test_packaged_assets(self):
        manifest = source('builder/source-files.txt').splitlines()
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            runpy.run_path(str(ROOT / 'scripts/configure-management.py'))['payload'](ROOT, root)
            for name in SHARED:
                self.assertIn('brand/' + name, manifest)
                for target in ('brand', 'desktop'):
                    actual = root / 'usr/share/code-swarm' / target / name
                    self.assertEqual(actual.read_bytes(), (ROOT / 'brand' / name).read_bytes())
            nginx = (root / 'etc/nginx/sites-available/code-swarm-desktop').read_text()
            self.assertIn('image/svg+xml svg', nginx)

    def test_real_handlers_serve_identical_assets(self):
        studio = runpy.run_path(str(ROOT / 'builder/onboard.py'))
        settings = runpy.run_path(str(ROOT / 'product/code-swarm-settings'))
        fleet = runpy.run_path(str(ROOT / 'tests/preview_fleet.py'))
        demo = fleet['Demo']()
        for prefix, make in [
                ('/', lambda port: studio['make_handler'](port, 'synthetic', None)),
                ('/settings/', lambda port: settings['make_handler'](None, port)),
                ('/', lambda port: fleet['server']['handler'](demo, port))]:
            with http.server.HTTPServer(('127.0.0.1', 0), None) as server:
                server.RequestHandlerClass = make(server.server_port)
                thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
                thread.start()
                try:
                    for name, mime in SHARED.items():
                        conn = http.client.HTTPConnection(*server.server_address, timeout=4)
                        try:
                            conn.request('GET', prefix + name)
                            response = conn.getresponse()
                            self.assertEqual(response.status, 200)
                            self.assertEqual(response.headers.get_content_type(), mime)
                            self.assertEqual(response.read(), (ROOT / 'brand' / name).read_bytes())
                        finally:
                            conn.close()
                finally:
                    server.shutdown()
                    thread.join()
        for force in (False, True):
            rows = demo.snapshot(force=force)['devices']
            self.assertEqual(len(rows), 3)
            self.assertTrue(all(row.get('settings_url') for row in rows))

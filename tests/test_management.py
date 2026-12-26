import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
remote = runpy.run_path(str(ROOT / 'product/code-swarm-remote-helper'))
update = runpy.run_path(str(ROOT / 'product/code-swarm-update-helper'))
package = runpy.run_path(str(ROOT / 'packaging/build-deb.py'))
HOST = 'worker.example.ts.net'

class RouteTests(unittest.TestCase):
    def config(self):
        return {'TCP': {'443': {'HTTPS': True}}, 'Web': {HOST + ':443': {'Handlers': {'/': {'Proxy': remote['TARGET']}}}}}
    def test_empty_and_owned(self):
        self.assertEqual(remote['route_state']({}, HOST), 'missing')
        self.assertEqual(remote['route_state']({'TCP':None, 'Web':None, 'AllowFunnel':None}, HOST), 'missing')
        self.assertEqual(remote['route_state'](self.config(), HOST), 'owned')
    def test_preserves_t3(self):
        config = self.config(); config['TCP']['8443'] = {'HTTPS': True}
        config['Web'][HOST + ':8443'] = {'Handlers': {'/': {'Proxy': 'http://127.0.0.1:3773'}}}
        original = json.dumps(config)
        self.assertEqual(remote['route_state'](config, HOST), 'owned')
        self.assertEqual(json.dumps(config), original)
    def test_public_and_conflicting_routes_rejected(self):
        for change in ('funnel', 'path', 'proxy', 'tcp', 'otherhost'):
            config = self.config()
            if change == 'funnel': config['AllowFunnel'] = {HOST + ':443': True}
            if change == 'path': config['Web'][HOST + ':443']['Handlers']['/other'] = {'Proxy': 'http://127.0.0.1:80'}
            if change == 'proxy': config['Web'][HOST + ':443']['Handlers']['/']['Proxy'] = 'http://127.0.0.1:80'
            if change == 'tcp': config['TCP']['443'] = {'TCPForward': 'localhost:80'}
            if change == 'otherhost': config['Web']['other.example.ts.net:443'] = config['Web'].pop(HOST + ':443')
            self.assertEqual(remote['route_state'](config, HOST), 'conflict', change)
    def test_disconnect_stops_desktop(self):
        scope = remote['reconcile'].__globals__
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp); (path/'automatic').touch(); (path/'enabled').touch()
            with patch.dict(scope, CONFIG=path), patch.dict(scope, run=lambda *a: subprocess.CompletedProcess(a, 0, b'{"BackendState":"Stopped"}')), patch.dict(scope, stop=lambda: calls.append('stop'), state=lambda *a: calls.append(a)):
                calls=[]; remote['reconcile']()
                self.assertEqual(calls[0], 'stop'); self.assertEqual(calls[1][0], 'waiting')
    def test_off_does_not_touch_services(self):
        with tempfile.TemporaryDirectory() as temp:
            with patch.dict(remote['reconcile'].__globals__, CONFIG=Path(temp), run=lambda *a: self.fail('off must do nothing')):
                remote['reconcile']()
    def test_reconcile_skips_redundant_nginx_test_when_healthy(self):
        scope = remote['reconcile'].__globals__
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp); (path/'automatic').touch(); (path/'enabled').touch()
            calls = []
            def fake_run(*args, **kwargs):
                calls.append(args)
                if args[:2] == ('/usr/bin/tailscale', 'status'):
                    return subprocess.CompletedProcess(args, 0, json.dumps({'BackendState': 'Running', 'Self': {'DNSName': HOST + '.'}}).encode())
                if args[:3] == ('/usr/bin/tailscale', 'serve', 'status'):
                    return subprocess.CompletedProcess(args, 0, json.dumps(self.config()).encode())
                return subprocess.CompletedProcess(args, 0, b'')
            states = []
            with patch.dict(scope, CONFIG=path, run=fake_run, services_active=lambda: True, state=lambda *a: states.append(a)):
                remote['reconcile']()
            self.assertFalse(any('/usr/sbin/nginx' in c for c in calls))
            self.assertEqual(states[-1][0], 'on')
    def test_reconcile_writes_attention_even_if_stop_fails(self):
        scope = remote['reconcile'].__globals__
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp); (path/'automatic').touch(); (path/'enabled').touch()
            states = []
            def fail_run(*args, **kwargs):
                raise subprocess.CalledProcessError(1, args)
            with patch.dict(scope, CONFIG=path, run=fail_run, state=lambda *a: states.append(a)), \
                 patch('subprocess.run', return_value=subprocess.CompletedProcess([], 1)):
                remote['reconcile']()
            self.assertEqual(states[-1][0], 'attention')
    def test_enable_sets_traversable_config_dir_mode(self):
        text = (ROOT / 'product/code-swarm-remote-helper').read_text()
        self.assertIn('os.chmod(CONFIG, 0o755)', text)

class PackageTests(unittest.TestCase):
    def test_staging_has_no_identity_or_auto_remote_enable(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp); package['stage'](root, '0.2.0')
            self.assertTrue((root/'usr/local/libexec/code-swarm-remote-helper').exists())
            self.assertFalse((root/'etc/codex-remote').exists())
            self.assertFalse((root/'etc/code-swarm/computer-name').exists())
            for name in ('usr/local/bin/code-swarm-name', 'usr/local/bin/codeswarm_identity.py', 'usr/local/libexec/code-swarm-name-helper', 'usr/share/polkit-1/actions/com.codeswarm.name.policy', 'usr/local/bin/code-swarm-status-broker', 'usr/share/code-swarm/fleet/server.py'):
                self.assertTrue((root/name).exists(), name)
            self.assertIn('usr/share/code-swarm/LICENSE', (root/'DEBIAN/preinst').read_text())
            self.assertIn('OnUnitInactiveSec=45', (root/'usr/lib/systemd/system/code-swarm-remote.timer').read_text())
            post = (root/'DEBIAN/postinst').read_text()
            self.assertIn('enable --now code-swarm-t3-update.timer', post)
            self.assertTrue((root/'usr/local/bin/codeswarm_t3.py').is_file())
            unit = (root/'usr/lib/systemd/system/code-swarm-t3-update.service').read_text()
            self.assertIn('ExecStart=/usr/local/bin/code-swarm-update-tools sync-t3', unit)
            self.assertNotIn('restart', unit)
            self.assertNotIn('enable --now code-swarm-remote', post)
            self.assertNotIn('reboot', '\n'.join(x for x in post.splitlines() if not x.startswith('#')))
            self.assertIn('/var/backups/code-swarm-management/initial', (root/'DEBIAN/preinst').read_text())
            for script in ('preinst','postinst','prerm'):
                subprocess.run(['sh','-n',str(root/'DEBIAN'/script)], check=True)
    def test_reject_versions_that_can_inject_control_fields(self):
        for value in ('1\nDepends: evil','../../tmp','-1','1;rm'):
            with self.assertRaises(ValueError): package['stage'](Path('/unused'), value)
    def test_downloads_never_install_or_remove(self):
        self.assertIn('--error-on=any',update['command']('check'))
        args=update['command']('scheduled')
        self.assertIn('--download-only',args); self.assertIn('--no-remove',args)
        self.assertIn('APT::Get::AllowUnauthenticated=false',args)
        self.assertNotIn('--yes',update['command']('install'))
        with self.assertRaises(ValueError): update['command']('shell')
    def test_image_inputs_are_bundled(self):
        manifest=(ROOT/'builder/source-files.txt').read_text().splitlines()
        for name in ('product/code-swarm-remote-helper','product/desktop/keys.mjs','scripts/configure-management.py'):
            self.assertIn(name,manifest)


class DesktopRedirectTests(unittest.TestCase):
    def test_nginx_redirect_preserves_external_https_origin(self):
        import http.client
        import shutil
        import socket
        import time
        nginx = shutil.which('nginx') or ('/usr/sbin/nginx' if Path('/usr/sbin/nginx').exists() else None)
        if not nginx: self.skipTest('Real nginx regression check requires Debian nginx')
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            runpy.run_path(str(ROOT / 'scripts/configure-management.py'))['payload'](ROOT, root)
            with socket.socket() as sock:
                sock.bind(('127.0.0.1', 0)); port = sock.getsockname()[1]
            server = (root/'etc/nginx/sites-available/code-swarm-desktop').read_text().replace('127.0.0.1:6080', '127.0.0.1:' + str(port))
            config = root/'nginx.conf'
            config.write_text('pid '+str(root/'nginx.pid')+';\nevents {}\nhttp {\n'+server+'\n}\n')
            process = subprocess.Popen([nginx, '-p', str(root), '-c', str(config), '-g', 'daemon off;'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                for attempt in range(50):
                    connection = http.client.HTTPConnection('127.0.0.1', port, timeout=1)
                    try:
                        connection.request('GET', '/', headers={'Host':'worker.example.ts.net', 'X-Forwarded-Proto':'https'})
                        response = connection.getresponse()
                        self.assertEqual(response.status,302)
                        self.assertEqual(response.getheader('Location'),'/desktop/desktop.html')
                        response.read(); connection.close(); break
                    except ConnectionRefusedError:
                        connection.close()
                        if process.poll() is not None: self.fail('nginx failed to start')
                        time.sleep(.02)
                else: self.fail('nginx did not become ready')
                connection = http.client.HTTPConnection('127.0.0.1', port, timeout=1)
                connection.request('GET','/desktop/desktop.html')
                response = connection.getresponse()
                self.assertEqual(response.status,401)
                self.assertIn('Basic',response.getheader('WWW-Authenticate'))
                response.read(); connection.close()
            finally:
                process.terminate(); process.wait(timeout=5)

if __name__ == '__main__': unittest.main()

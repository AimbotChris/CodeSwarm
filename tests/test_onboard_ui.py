"""Synthetic regression tests for CodeSwarm Studio web onboarding UI."""
import importlib.util
import json
from pathlib import Path
import socket
import tarfile
import tempfile
import threading
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('onboard', ROOT / 'builder/onboard.py')
onboard = importlib.util.module_from_spec(spec)
spec.loader.exec_module(onboard)

FAKE_TS = 'tskey-auth-SYNTHETIC-NOT-A-REAL-KEY'


DESTINATION = {'architecture': 'amd64', 'ram_gib': 8, 'disk_gb': 128}


class OnboardStudioTests(unittest.TestCase):
    def test_destination_is_explicit_and_does_not_follow_build_host(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(onboard.platform, 'machine', return_value='arm64'):
            for value in (None, {}, {'architecture': 'arm64'}, {'architecture': 'x86'},
                          dict(DESTINATION, ram_gib=0), dict(DESTINATION, disk_gb=True)):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    onboard.build_bundle_from_payload({'destination': value}, tmp)
            self.assertFalse(list(Path(tmp).iterdir()))
            result = onboard.build_bundle_from_payload({'destination': DESTINATION, 'generate_ssh_host_key': False}, tmp)
            self.assertEqual(json.loads(Path(result['recipe_path']).read_text())['destination'], DESTINATION)
            self.assertEqual(onboard.check_job_destination(result), Path(result['recipe_path']))
            for other in (dict(DESTINATION, ram_gib=16), {'architecture': 'arm64'}, None):
                with self.assertRaises(ValueError):
                    onboard.check_job_destination(dict(result, destination=other))

    def test_inspect_never_recursively_globs_home(self):
        src = (ROOT / 'builder/onboard.py').read_text(encoding='utf-8')
        self.assertNotIn("glob('**/", src)
        self.assertNotIn('glob("**/', src)

    def test_sha512_crypt_matches_official_drepper_vector(self):
        # Official Ulrich Drepper SHA-512 crypt reference vector (RFC / glibc).
        self.assertEqual(
            onboard.enr.sha512_crypt('Hello world!', salt='saltstring'),
            '$6$saltstring$svn8UoSVapNtMuq1ukKS4tPQd8iKwSMHWjl/O817G3uBnIFNjnQJuesI68u4OTLiBFdcbYEdFCoEOfaS35inz1',
        )

    def test_build_bundle_from_payload_packs_secrets_and_redacts_revoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            out_base = Path(tmp) / 'builds'
            payload = {
                'destination': DESTINATION,
                'computer_name': 'Studio Mini',
                'hostname': 'studio-mini',
                'timezone': 'America/New_York',
                'username': 'alice',
                'linux_password': 'synthetic-linux-password',
                'git_name': 'Alice Example',
                'git_email': 'alice@example.invalid',
                'generate_ssh_host_key': True,
                'authorized_keys': ['ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAISyntheticKey alice@mac'],
                'tools': ['t3', 'claude', 'codex', 'development'],
                'startup': 't3',
                'agent_mode': True,
                'passwordless_sudo': True,
                'unattended_single_disk': True,
                'single_disk_confirm': 'SINGLE-DISK-ERASE',
                'web_password': 'synthetic-web-password-123',
                'wifi_ssid': 'StudioWiFi',
                'wifi_password': 'synthetic-wifi-pass',
                'tailscale_key': FAKE_TS,
                'tailscale_tags': 'tag:codeswarm',
                'claude_kind': 'oauth',
                'claude_token': 'synthetic-claude-token-0000000001',
                'openai_api_key': 'sk-synthetic-openai-0000000001',
                'generate_github_key': True,
                'add_github_key': False,
                'output_base': str(out_base),
            }
            res = onboard.build_bundle_from_payload(payload)
            self.assertTrue(res['ok'])
            bundle = Path(res['bundle_path'])
            recipe = Path(res['recipe_path'])
            self.assertTrue(bundle.is_file())
            self.assertTrue(recipe.is_file())
            self.assertEqual(bundle.stat().st_mode & 0o777, 0o600)
            self.assertEqual(Path(res['output_dir']).stat().st_mode & 0o777, 0o700)

            # Verify REVOKE.md contains no raw secrets.
            for secret in (FAKE_TS, 'synthetic-wifi-pass', 'synthetic-web-password-123', 'synthetic-linux-password', 'synthetic-claude-token'):
                self.assertNotIn(secret, res['revoke_md'])
            self.assertIn(res['box_id'], res['revoke_md'])

            # Verify tar contains expected Bundle v2 members.
            with tarfile.open(bundle) as tar:
                names = set(tar.getnames())
            for expected in ('manifest.json', 'identity.json', 'ssh_host_ed25519_key', 'authorized_keys',
                             'wifi.nmconnection', 'authkey', 'tailscale-tags', 'web.htpasswd',
                             'claude-token', 'openai-api-key', 'github-key', 'github-key.pub'):
                self.assertIn(expected, names)

            # Recipe never contains secrets.
            recipe_text = recipe.read_text()
            self.assertNotIn(FAKE_TS, recipe_text)
            self.assertNotIn('synthetic-wifi-pass', recipe_text)

    def test_single_disk_requires_confirmation_and_refuses_repo_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            with self.assertRaises(ValueError):
                onboard.build_bundle_from_payload({
                    'destination': DESTINATION,
                    'unattended_single_disk': True,
                    'single_disk_confirm': 'wrong',
                    'output_base': tmp,
                })
        with self.assertRaises(ValueError):
            onboard.build_bundle_from_payload({'output_base': str(ROOT / 'bad-out'), 'destination': DESTINATION})

    def test_empty_tool_selection_and_owner_opt_in(self):
        with tempfile.TemporaryDirectory() as tmp:
            payload = {'destination': DESTINATION, 'tools': [], 'startup': 'none', 'generate_ssh_host_key': False}
            result = onboard.build_bundle_from_payload(payload, tmp)
            recipe = json.loads(Path(result['recipe_path']).read_text())
            self.assertEqual(recipe['tools'], [])
            self.assertFalse(recipe.get('agent_mode'))
            with self.assertRaises(ValueError):
                onboard.build_bundle_from_payload(dict(payload, agent_mode='false'), tmp)
        with tempfile.TemporaryDirectory() as tmp:
            result = onboard.build_bundle_from_payload(dict(payload, agent_mode=True, passwordless_sudo=False), tmp)
            with tarfile.open(result['bundle_path']) as archive:
                identity = json.load(archive.extractfile('identity.json'))
            self.assertTrue(identity['passwordless_sudo'])

    def test_mint_read_requires_server_owned_job_and_is_single_use(self):
        jobs = onboard.JobRunner()
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / 'cs-codex-mint-example'
            (folder / 'codex').mkdir(parents=True)
            (folder / 'codex/auth.json').write_text('{}')
            with self.assertRaises(ValueError):
                jobs.take_mint(str(folder))
            self.assertTrue(folder.exists())
            jobs.jobs['example'] = {'status': 'done'}
            jobs.mints['example'] = folder
            self.assertEqual(jobs.take_mint('example'), '{}')
            self.assertFalse(folder.exists())
            with self.assertRaises(ValueError):
                jobs.take_mint('example')

    def test_http_server_enforces_csrf_and_loopback_host(self):
        with socket.socket() as s:
            s.bind(('127.0.0.1', 0))
            port = s.getsockname()[1]
        token = 'synthetic-csrf-token'
        jobs = onboard.JobRunner()
        srv = onboard.http.server.ThreadingHTTPServer(('127.0.0.1', port), onboard.make_handler(port, token, jobs))
        thread = threading.Thread(target=srv.serve_forever, daemon=True)
        thread.start()
        try:
            with urllib.request.urlopen(f'http://127.0.0.1:{port}/', timeout=3) as r:
                self.assertIn(b'CodeSwarm Studio', r.read())
            with patch.object(onboard, 'inspect_host', return_value={'host': {'system': 'Darwin'}, 'tools': {}, 'defaults': {}, 'ssh_pubkeys': [], 'usb_disks': []}):
                with urllib.request.urlopen(f'http://127.0.0.1:{port}/api/inspect', timeout=3) as r:
                    data = json.loads(r.read().decode())
                    self.assertEqual(data['csrf_token'], token)
            # Missing CSRF -> 403
            req = urllib.request.Request(
                f'http://127.0.0.1:{port}/api/build-bundle',
                data=b'{}',
                headers={'Content-Type': 'application/json'},
                method='POST',
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(req, timeout=3)
            self.assertEqual(ctx.exception.code, 403)
            # Changing the destination cannot enqueue a mismatched ISO job.
            for action in ('build-clean', 'personalize'):
                with self.subTest(action=action), patch.object(jobs, 'start') as start:
                    url = f'http://127.0.0.1:{port}/api/job/{action}'
                    request = urllib.request.Request(
                        url, data=json.dumps({'destination': {'architecture': 'arm64'}}).encode(),
                        headers={'Content-Type': 'application/json', 'X-CodeSwarm-CSRF': token})
                    with self.assertRaises(urllib.error.HTTPError) as rejected:
                        urllib.request.urlopen(request, timeout=3)
                    self.assertEqual(rejected.exception.code, 400)
                    self.assertIn(b'ARM64', rejected.exception.read())
                    start.assert_not_called()
            # Valid CSRF -> 200
            with tempfile.TemporaryDirectory() as tmp:
                req2 = urllib.request.Request(
                    f'http://127.0.0.1:{port}/api/build-bundle',
                    data=json.dumps({'destination': DESTINATION, 'computer_name': 'HTTP Test', 'generate_ssh_host_key': False, 'output_base': tmp}).encode(),
                    headers={'Content-Type': 'application/json', 'X-CodeSwarm-CSRF': token},
                    method='POST',
                )
                with urllib.request.urlopen(req2, timeout=5) as r2:
                    body = json.loads(r2.read().decode())
                    self.assertTrue(body['ok'])
                    self.assertTrue(Path(body['recipe_path']).is_file())
        finally:
            srv.shutdown()
            srv.server_close()


if __name__ == '__main__':
    unittest.main()

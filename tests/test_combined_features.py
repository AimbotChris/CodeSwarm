"""Synthetic regression tests for COMBINED-PLAN features.

No real credentials, disks, VMs, or live network/provider calls.
"""
import importlib.machinery
import importlib.util
import io
import json
import os
from pathlib import Path
import runpy
import socket
import subprocess
import sys
import tarfile
import tempfile
import threading
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import urllib.error
import urllib.request

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'builder'))
sys.path.insert(0, str(ROOT / 'product'))

FAKE_TS = 'tskey-auth-SYNTHETIC-NOT-A-REAL-KEY'


def load_script(name, rel_path):
    loader = importlib.machinery.SourceFileLoader(name, str(ROOT / rel_path))
    spec = importlib.util.spec_from_loader(name, loader)
    mod = importlib.util.module_from_spec(spec)
    loader.exec_module(mod)
    return mod


enr = load_script('cs_enr', 'builder/enrollment.py')
collect_mod = load_script('cs_collect', 'builder/collect.py')
personalize_mod = load_script('cs_pers', 'builder/personalize.py')
firstboot_mod = load_script('cs_fb', 'builder/firstboot.py')
recipe_mod = runpy.run_path(str(ROOT / 'builder/recipe.py'))
agent_helper = load_script('cs_agent_helper', 'product/code-swarm-agent-mode-helper')
cli_mod = load_script('cs_cli', 'product/code-swarm')
history_mod = load_script('cs_hist', 'product/codeswarm_history.py')
spaced_mod = load_script('cs_spaced', 'product/code-swarm-spaced')
space_cli = load_script('cs_space_cli', 'product/code-swarm-space')
mcp_mod = load_script('cs_mcp', 'product/code-swarm-desktop-mcp')
settings_mod = load_script('cs_settings', 'product/code-swarm-settings')
settings_admin = load_script('cs_settings_admin', 'product/code-swarm-settings-admin')
update_tools = load_script('cs_upd_tools', 'product/code-swarm-update-tools')
cfg_update = load_script('cs_cfg_upd', 'product/code-swarm-config-update')
fleet_mod = load_script('cs_fleet', 'fleet/server.py')
mac_mod = load_script('cs_mac', 'builder/mac.py')


class EnrollmentBundleTests(unittest.TestCase):
    def test_recipe_accepts_closed_enrollment_and_rejects_secrets(self):
        valid = {
            'schema': 1, 'tools': ['t3', 'claude'], 'startup': 't3',
            'agent_mode': True, 'tuning': True,
            'enrollment': {'tailscale': 'authkey', 'wifi': True, 'claude': 'setup-token', 'codex': 'api-key', 'github_ssh': True},
        }
        parsed = recipe_mod['validate'](valid)
        self.assertEqual(parsed['enrollment']['claude'], 'setup-token')
        self.assertTrue(parsed['agent_mode'])
        for bad in [
            {**valid, 'enrollment': {'tailscale': FAKE_TS}},
            {**valid, 'enrollment': {'wifi': 'my-password'}},
            {**valid, 'enrollment': {'unknown': True}},
            {**valid, 'agent_mode': 'yes'},
        ]:
            with self.assertRaises(ValueError):
                recipe_mod['validate'](bad)

    def test_pack_extract_and_revoke_md_never_leak_secrets(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            src = root / 'stage'
            src.mkdir(mode=0o700)
            manifest = {
                'version': 2, 'box_id': 'cs-synth01',
                'created_at': '2026-12-25T00:00:00Z',
                'items': {'tailscale': {'kind': 'authkey'}, 'wifi': {'ssid': 'TestNet'}},
            }
            (src / 'manifest.json').write_text(json.dumps(manifest))
            (src / 'authkey').write_text(FAKE_TS + '\n')
            (src / 'wifi.nmconnection').write_text(enr.render_nm_wifi('TestNet', 'synthetic-wifi-pass'))
            tar_path = root / 'bundle.tar'
            enr.pack_bundle(src, tar_path)
            self.assertEqual(tar_path.stat().st_mode & 0o777, 0o600)

            revoke = enr.render_revoke_md(manifest)
            self.assertIn('cs-synth01', revoke)
            self.assertNotIn(FAKE_TS, revoke)
            self.assertNotIn('synthetic-wifi-pass', revoke)

            out_dir = root / 'extracted'
            extracted = enr.extract_bundle(tar_path, out_dir)
            self.assertEqual(extracted['box_id'], 'cs-synth01')
            self.assertEqual((out_dir / 'authkey').stat().st_mode & 0o777, 0o600)

            # Reject path traversal in tar archive.
            evil_tar = root / 'evil.tar'
            with tarfile.open(evil_tar, 'w') as tar:
                info = tarfile.TarInfo('../escape')
                info.size = 1
                tar.addfile(info, io.BytesIO(b'x'))
            with self.assertRaises(ValueError):
                enr.extract_bundle(evil_tar, root / 'evil_out')

    def test_personalize_v1_and_v2_stdin_builders(self):
        with tempfile.TemporaryDirectory() as tmp:
            work = Path(tmp)
            fake_stdin = SimpleNamespace(buffer=enr.io.BytesIO((FAKE_TS + '\n').encode()))
            with patch.object(personalize_mod.sys, 'stdin', fake_stdin):
                tar_path, manifest = personalize_mod.build_bundle_from_stdin(work, bundle_stdin=False)
            self.assertTrue(tar_path.is_file())
            self.assertEqual(manifest['version'], 2)
            self.assertIn('tailscale', manifest['items'])

    def test_firstboot_v2_applies_items_deletes_secrets_and_prevents_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / 'proc').mkdir()
            (root / 'proc/cmdline').write_text('root=/dev/vda1 quiet')
            (root / 'var/lib/code-swarm').mkdir(parents=True)
            (root / 'var/lib/code-swarm/admin-provisioned').write_text('ok\n')
            (root / 'etc/code-swarm').mkdir(parents=True)
            (root / 'etc/code-swarm/owner').write_text('alice\n')
            folder = root / 'etc/code-swarm-enrollment'
            folder.mkdir(mode=0o700)
            manifest = {
                'version': 2, 'box_id': 'cs-fbtest01',
                'items': {
                    'wifi': {'ssid': 'LabNet'},
                    'tailscale': {'kind': 'authkey'},
                    'web-access': {'kind': 'htpasswd'},
                    'claude': {'kind': 'oauth'},
                    'codex-api': {'kind': 'api'},
                    'opencode': {'providers': ['openai']},
                },
            }
            (folder / 'manifest.json').write_text(json.dumps(manifest))
            (folder / 'wifi.nmconnection').write_text(enr.render_nm_wifi('LabNet', 'synthetic-psk-1234'))
            (folder / 'authkey').write_text(FAKE_TS + '\n')
            (folder / 'web.htpasswd').write_text('alice:$2y$05$SyntheticHashValueForTestingOnly000000000000000000000\n')
            (folder / 'claude-token').write_text('synthetic-claude-oauth-token-000001\n')
            (folder / 'openai-api-key').write_text('sk-synthetic-openai-key-00000001\n')
            (folder / 'opencode-auth.json').write_text('{"openai":{"type":"api","key":"synthetic"}}\n')

            with patch.object(firstboot_mod.os, 'geteuid', return_value=0), \
                 patch.object(firstboot_mod, 'secure_dir', return_value=True), \
                 patch.object(firstboot_mod, 'secure_key', return_value=True), \
                 patch.object(firstboot_mod, 'run', return_value=0), \
                 patch.object(firstboot_mod.subprocess, 'run', return_value=SimpleNamespace(stdout=b'{"BackendState":"Running"}')):
                rc = firstboot_mod.main(root)

            self.assertEqual(rc, 0)
            # Bundle secrets deleted immediately.
            for secret in ('wifi.nmconnection', 'authkey', 'web.htpasswd', 'claude-token', 'openai-api-key', 'opencode-auth.json', 'manifest.json'):
                self.assertFalse((folder / secret).exists(), secret)
            self.assertEqual((root / 'etc/codex-remote').stat().st_mode & 0o777, 0o755)
            self.assertEqual((root / 'etc/codex-remote/web.htpasswd').stat().st_mode & 0o777, 0o640)
            self.assertTrue((root / 'etc/codex-remote/automatic').is_file())
            self.assertTrue((root / 'etc/codex-remote/enabled').is_file())
            # Installed targets exist with mode 0600.
            home = root / 'home/alice'
            claude_cfg = json.loads((home / '.claude/settings.json').read_text())
            self.assertEqual(claude_cfg['env']['CLAUDE_CODE_OAUTH_TOKEN'], 'synthetic-claude-oauth-token-000001')
            self.assertEqual((home / '.claude/settings.json').stat().st_mode & 0o777, 0o600)
            self.assertEqual(json.loads((home / '.codex/auth.json').read_text())['OPENAI_API_KEY'], 'sk-synthetic-openai-key-00000001')
            self.assertTrue((home / '.local/share/opencode/auth.json').is_file())
            self.assertTrue((root / 'etc/NetworkManager/system-connections/codeswarm-wifi.nmconnection').is_file())
            # Summary JSON contains statuses only, zero secrets.
            summary_raw = (root / 'var/lib/code-swarm/enrollment-status.json').read_text()
            self.assertEqual(json.loads(summary_raw)['overall'], 'complete')
            self.assertNotIn(FAKE_TS, summary_raw)
            self.assertNotIn('synthetic-claude-oauth-token', summary_raw)
            # History recorded.
            events = history_mod.read_events(root / 'var/lib/code-swarm/history.jsonl')
            self.assertEqual(events[-1]['event'], 'firstboot-enrollment')


class AgentModeAndOverlayTests(unittest.TestCase):
    def test_configure_agent_overlay_respects_tuning_flag(self):
        configure = runpy.run_path(str(ROOT / 'scripts/configure-agent.py'))['configure']
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / 'src'
            bld = Path(tmp) / 'bld'
            (src / 'builder').mkdir(parents=True)
            (src / 'config/on-box').mkdir(parents=True)
            (src / 'config/nftables').mkdir(parents=True)
            (src / 'builder/recipe.py').write_text((ROOT / 'builder/recipe.py').read_text())
            (src / 'config/on-box/AGENTS.md').write_text((ROOT / 'config/on-box/AGENTS.md').read_text())
            (src / 'config/nftables/code-swarm-agent.nft').write_text((ROOT / 'config/nftables/code-swarm-agent.nft').read_text())
            configure(src, bld)
            self.assertTrue((bld / 'config/includes.chroot/etc/code-swarm/AGENTS.md').is_file())
            self.assertTrue((bld / 'config/includes.chroot/etc/code-swarm/nftables/code-swarm-agent.nft').is_file())
            self.assertFalse((bld / 'config/includes.chroot/etc/sysctl.d/60-code-swarm-tuning.conf').exists())
            (src / 'config/workflow.json').write_text(json.dumps({'schema': 1, 'tools': ['t3', 'claude'], 'startup': 't3', 'tuning': True}))
            configure(src, bld)
            self.assertIn('fs.inotify.max_user_watches = 524288', (bld / 'config/includes.chroot/etc/sysctl.d/60-code-swarm-tuning.conf').read_text())

    def test_agent_mode_enable_and_disable_writes_and_cleans_dropins(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            acct = SimpleNamespace(pw_name='alice', pw_uid=1000, pw_dir=str(root))
            with patch.object(agent_helper.pwd, 'getpwuid', return_value=acct), \
                 patch.object(agent_helper, 'FLAG', root / 'agent-mode'), \
                 patch.object(agent_helper, 'SLEEP_DROPIN', root / 'sleep.conf'), \
                 patch.object(agent_helper, 'SYSCTL_DROPIN', root / 'sysctl.conf'), \
                 patch.object(agent_helper, 'SECURITY_APT_CONF', root / 'security-apt.conf'), \
                 patch.object(agent_helper, 'SUDOERS_DROPIN', root / '20-code-swarm-agent'), \
                 patch.object(agent_helper, 'OPEN_PORTS_DIR', root / 'open-ports.d'), \
                 patch.object(agent_helper, 'FIREWALL_RULES', root / 'missing.nft'), \
                 patch.object(agent_helper, 'HISTORY', root / 'history.jsonl'), \
                 patch.object(agent_helper, 'set_performance_governor', return_value=2), \
                 patch.object(agent_helper.subprocess, 'run', return_value=SimpleNamespace(returncode=0)) as run:
                with self.assertRaises(ValueError):
                    agent_helper.enable(acct)
                self.assertFalse(agent_helper.SUDOERS_DROPIN.exists())
                agent_helper.FIREWALL_RULES.touch()
                run.return_value.returncode = 1
                with self.assertRaises(RuntimeError):
                    agent_helper.enable(acct)
                self.assertFalse(agent_helper.FLAG.exists())
                run.return_value.returncode = 0
                with patch.object(agent_helper, 'required', side_effect=[None, None, RuntimeError('load failed')]):
                    with self.assertRaises(RuntimeError):
                        agent_helper.enable(acct)
                self.assertFalse(agent_helper.FLAG.exists())
                self.assertFalse(agent_helper.SUDOERS_DROPIN.exists())
                history = agent_helper.HISTORY
                self.assertEqual(history_mod.read_events(history)[-1]['action'], 'disable')
                res = agent_helper.enable(acct)
                self.assertTrue(res['enabled'])
                self.assertTrue(res['security_updates'])
                self.assertTrue(res['passwordless_sudo'])
                self.assertTrue((root / 'sleep.conf').is_file())
                self.assertIn('kernel.panic = 10', (root / 'sysctl.conf').read_text())
                self.assertIn('Automatic-Reboot "false"', (root / 'security-apt.conf').read_text())
                sudoers = root / '20-code-swarm-agent'
                self.assertEqual(sudoers.stat().st_mode & 0o777, 0o440)
                self.assertIn('alice ALL=(ALL:ALL) NOPASSWD: ALL', sudoers.read_text())
                commands = [c.args[0] for c in run.call_args_list]
                self.assertTrue(any(c[5:10] == ['XDG_RUNTIME_DIR=/run/user/1000', '/usr/bin/systemctl', '--user', 'add-wants', 'default.target']
                                    and 'code-swarm-settings.service' in c for c in commands))
                self.assertTrue(any(c[0] == '/usr/sbin/visudo' for c in commands))
                res2 = agent_helper.disable(acct)
                self.assertFalse(res2['enabled'])
                self.assertFalse(res2['passwordless_sudo'])
                self.assertFalse((root / 'sleep.conf').exists())
                self.assertFalse((root / 'sysctl.conf').exists())
                self.assertFalse((root / 'security-apt.conf').exists())
                self.assertFalse(sudoers.exists())
                self.assertFalse((root / 'passwordless-owner').exists())
                self.assertEqual(len(history_mod.read_events(root / 'history.jsonl')), 3)


class DoctorHistoryAndKeyExpiryTests(unittest.TestCase):
    def test_key_expiry_parsing_and_fleet_warning(self):
        now = 1_700_000_000.0
        self.assertIsNone(cli_mod.parse_key_expiry_days('0001-01-01T00:00:00Z', now=now))
        # 10 days ahead -> warn
        soon = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 10 * 86400))
        far = time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime(now + 120 * 86400))
        self.assertAlmostEqual(cli_mod.parse_key_expiry_days(soon, now=now), 10.0, delta=0.2)
        peer = {'HostName': 'mini', 'DNSName': 'mini.example.ts.net.', 'Online': True, 'KeyExpiry': soon}
        row = fleet_mod.peer_row(peer, {}, now=now)
        self.assertTrue(row['key_expiry_warning'])
        peer['KeyExpiry'] = far
        self.assertFalse(fleet_mod.peer_row(peer, {}, now=now)['key_expiry_warning'])

    def test_doctor_share_redacts_secrets_and_identities(self):
        synth_api = 'sk-' + 'proj-' + 'SYNTHETIC' + '0' * 20
        raw = f'Host: worker.example.ts.net 100.64.1.22 /home/alice key={FAKE_TS} api={synth_api}'
        redacted = cli_mod.redact(raw)
        for sensitive in ('worker.example.ts.net', '100.64.1.22', '/home/alice', FAKE_TS, synth_api[:12]):
            self.assertNotIn(sensitive, redacted)

    def test_offline_guide_loads_and_filters(self):
        full = cli_mod.load_guide()
        self.assertIn('Tailscale 180-Day Key Expiry', full)
        filtered = cli_mod.load_guide('playwright')
        self.assertIn('Playwright', filtered)
        self.assertNotIn('180-Day', filtered)


class VirtualScreensAndMcpTests(unittest.TestCase):
    def test_space_manager_lifecycle_and_cap(self):
        with tempfile.TemporaryDirectory() as tmp:
            mgr = spaced_mod.SpaceManager(base_dir=tmp, max_spaces=2, dry_run=True)
            s1 = mgr.create(label='agent-1')
            s2 = mgr.create(label='agent-2')
            self.assertNotEqual(s1['display'], s2['display'])
            with self.assertRaises(RuntimeError):
                mgr.create(label='agent-3')
            watched = mgr.watch(s1['id'], takeover=False)
            self.assertTrue(watched['vnc_view_only'])
            self.assertEqual(watched['vnc_port'], 5900 + s1['display_num'])
            taken = mgr.watch(s1['id'], takeover=True)
            self.assertFalse(taken['vnc_view_only'])
            self.assertTrue(mgr.close(s1['id']))
            self.assertEqual(len(mgr.list_spaces()), 1)
            mgr.close_all()

    def test_desktop_mcp_blocks_physical_display_and_runs_two_step_drag(self):
        with patch.dict(os.environ, {'DISPLAY': ':0'}, clear=False):
            resp = mcp_mod.handle_rpc({'jsonrpc': '2.0', 'id': 1, 'method': 'tools/call', 'params': {'name': 'click', 'arguments': {'x': 10, 'y': 10}}})
            self.assertTrue(resp['result']['isError'])
            self.assertIn(':0', resp['result']['content'][0]['text'])
        with patch.dict(os.environ, {'DISPLAY': ':20', 'CODE_SWARM_SPACE_ID': 'sp-12345678'}, clear=False), \
             patch.object(mcp_mod, 'require_managed_space'), \
             patch.object(mcp_mod.subprocess, 'run') as run_cmd:
            resp = mcp_mod.handle_rpc({'jsonrpc': '2.0', 'id': 2, 'method': 'tools/call', 'params': {'name': 'drag', 'arguments': {'x1': 10, 'y1': 20, 'x2': 110, 'y2': 120}}})
            self.assertFalse(resp['result'].get('isError', False))
            argv = run_cmd.call_args.args[0]
            self.assertEqual(argv[0], 'xdotool')
            # Intermediate move (60, 70) present for Openbox drag compatibility.
            self.assertIn('60', argv)
            self.assertIn('70', argv)


class SettingsWebAppTests(unittest.TestCase):
    def test_settings_http_api_csrf_and_config_stores(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            state = settings_mod.SettingsState(home=home)
            with patch.dict(os.environ, {'XDG_CONFIG_HOME': str(home / '.config')}), \
                 patch.object(state, 'doctor', return_value={'overall': 'ok', 'checks': []}):
                with socket.socket() as s:
                    s.bind(('127.0.0.1', 0))
                    port = s.getsockname()[1]
                srv = settings_mod.http.server.ThreadingHTTPServer(('127.0.0.1', port), settings_mod.make_handler(state, port))
                thread = threading.Thread(target=srv.serve_forever, daemon=True)
                thread.start()
                try:
                    with urllib.request.urlopen(f'http://127.0.0.1:{port}/settings/api/state', timeout=3) as r:
                        data = json.loads(r.read().decode())
                    csrf = data['csrf_token']
                    # POST without CSRF must be rejected 403.
                    req = urllib.request.Request(
                        f'http://127.0.0.1:{port}/settings/api/workflow',
                        data=json.dumps({'startup': 'claude', 'disabled_tools': ['chatgpt']}).encode(),
                        headers={'Content-Type': 'application/json'},
                        method='POST',
                    )
                    with self.assertRaises(urllib.error.HTTPError) as ctx:
                        urllib.request.urlopen(req, timeout=3)
                    self.assertEqual(ctx.exception.code, 403)
                    # POST with valid CSRF succeeds and writes workflow.json.
                    req2 = urllib.request.Request(
                        f'http://127.0.0.1:{port}/settings/api/workflow',
                        data=json.dumps({'startup': 'claude', 'disabled_tools': ['chatgpt']}).encode(),
                        headers={'Content-Type': 'application/json', 'X-CodeSwarm-CSRF': csrf},
                        method='POST',
                    )
                    with urllib.request.urlopen(req2, timeout=3) as r2:
                        self.assertTrue(json.loads(r2.read().decode())['ok'])
                    self.assertEqual(settings_mod.read_workflow(home)['startup'], 'claude')
                    # Reject invalid SSH key, accept valid ed25519 key.
                    with self.assertRaises(ValueError):
                        settings_mod.save_authorized_keys(['not-a-valid-key'], home=home)
                    keys = settings_mod.save_authorized_keys(['ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAISyntheticKey alice@test'], home=home)
                    self.assertEqual(len(keys), 1)
                finally:
                    srv.shutdown()
                    srv.server_close()


class ThreeWayConfigUpdateTests(unittest.TestCase):
    def test_three_way_preserves_local_edits_creates_backup_and_resumes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, new, target, backup, hist = [root / n for n in ('base', 'new', 'target', 'backup', 'history.jsonl')]
            for d in (base, new, target):
                d.mkdir()
            # 1. Clean file updated upstream -> apply
            (base / 'clean.conf').write_text('v1\n')
            (new / 'clean.conf').write_text('v2\n')
            (target / 'clean.conf').write_text('v1\n')
            # 2. Locally modified file -> kept_local
            (base / 'custom.conf').write_text('v1\n')
            (new / 'custom.conf').write_text('v2\n')
            (target / 'custom.conf').write_text('owner-custom\n')
            # 3. Unchanged upstream -> unchanged
            (base / 'same.conf').write_text('same\n')
            (new / 'same.conf').write_text('same\n')
            (target / 'same.conf').write_text('same\n')

            plan = cfg_update.plan_update(base, new, target)
            self.assertEqual(plan['apply'], ['clean.conf'])
            self.assertEqual(plan['kept_local'], ['custom.conf'])
            self.assertEqual(plan['unchanged'], ['same.conf'])

            res = cfg_update.apply_update(base, new, target, backup, history_path=hist)
            self.assertEqual((target / 'clean.conf').read_text(), 'v2\n')
            self.assertEqual((target / 'custom.conf').read_text(), 'owner-custom\n')
            self.assertFalse(res['services_restarted'])
            self.assertTrue(Path(res['backup']).is_file())
            self.assertEqual(Path(res['backup']).stat().st_mode & 0o777, 0o600)
            self.assertEqual(history_mod.read_events(hist)[-1]['event'], 'config-update')


class GuardrailUpdateFeatureTests(unittest.TestCase):
    def test_web_htpasswd_rejects_plaintext_and_accepts_hashes(self):
        with self.assertRaises(ValueError):
            enr.validate_web_htpasswd('alice:plaintext-password')
        valid = enr.validate_web_htpasswd('alice:$6$SyntheticSalt$SyntheticHashValue1234567890')
        self.assertTrue(valid.startswith('alice:$6$'))

    def test_settings_admin_bridge_validates_actions_and_confirmations(self):
        acct = SimpleNamespace(pw_uid=1000, pw_name='alice', pw_shell='/bin/bash')
        with self.assertRaises(ValueError):
            settings_admin.dispatch({'action': 'shell'}, acct)
        with self.assertRaises(ValueError):
            settings_admin.dispatch({'action': 'updates', 'subaction': 'install', 'confirm': 'yes'}, acct)
        with patch.object(settings_admin.subprocess, 'run', return_value=SimpleNamespace(returncode=0, stdout='{"enabled":true}', stderr='')) as run_cmd:
            res = settings_admin.dispatch({'action': 'agent-mode', 'mode': 'enable'}, acct)
            self.assertTrue(res['enabled'])
            self.assertEqual(run_cmd.call_args.args[0], ['/usr/local/libexec/code-swarm-agent-mode-helper', 'enable'])

    def test_update_tools_verifies_sha256_and_swaps_symlink_atomically(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            archive = root / 'codex.tar.gz'
            with tarfile.open(archive, 'w:gz') as tar:
                data = b'#!/bin/sh\necho v2\n'
                info = tarfile.TarInfo('bin/codex')
                info.size = len(data)
                info.mode = 0o755
                tar.addfile(info, io.BytesIO(data))
            good_hash = update_tools.sha256_file(archive)
            with self.assertRaises(ValueError):
                update_tools.validate_download_url('http://evil.example/codex.tar.gz')
            with self.assertRaises(ValueError):
                update_tools.apply_tool_update('codex', '0.200.0', '0' * 64, archive_path=archive, root=root)
            res = update_tools.apply_tool_update('codex', '0.200.0', good_hash, archive_path=archive, root=root)
            self.assertTrue(res['ok'])
            self.assertTrue((root / 'usr/local/bin/codex').is_symlink())
            self.assertEqual(history_mod.read_events(root / 'var/lib/code-swarm/history.jsonl')[-1]['event'], 'tool-update')

    def test_mac_usb_list_filters_only_external_whole_disks(self):
        import plistlib
        sample = plistlib.dumps({'AllDisksAndPartitions': [
            {'DeviceIdentifier': 'disk4', 'Size': 32 * 1024**3},
            {'DeviceIdentifier': 'disk4s1', 'Size': 32 * 1024**3},
        ]})
        info = dict(DeviceIdentifier='disk4', Whole=True, Internal=False, RemovableMedia=True,
                    VirtualOrPhysical='Physical', DeviceTreePath='synthetic-usb', BusProtocol='USB', TotalSize=32 * 1024**3)
        for override in ({'Internal': True}, {'RemovableMedia': False}, {'BusProtocol': 'Thunderbolt'},
                         {'DeviceTreePath': ''}, {'Whole': False}):
            self.assertEqual(mac_mod.list_external_usb_disks(sample, lambda dev: {**info, **override}), [])
        disks = mac_mod.list_external_usb_disks(sample, lambda dev: info)
        self.assertEqual([d['id'] for d in disks], ['disk4'])
        self.assertEqual(disks[0]['size_gib'], 32.0)


class AuditRegressions(unittest.TestCase):
    def test_interrupted_or_failed_claim_never_becomes_success(self):
        for claim in ('attempting', 'failed'):
            with self.subTest(claim=claim), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                folder = root / 'etc/code-swarm-enrollment'
                state = root / 'var/lib/code-swarm/enrollment'
                for directory in (folder, state, root / 'etc/code-swarm'):
                    directory.mkdir(parents=True)
                (root / 'etc/code-swarm/owner').write_text('alice')
                (folder / 'manifest.json').write_text(json.dumps({
                    'version': 2, 'box_id': 'cs-failed', 'items': {'wifi': {}}}))
                (folder / 'wifi.nmconnection').write_text('synthetic')
                (state / 'wifi.status').write_text(claim)
                with patch.object(firstboot_mod, 'secure_key', return_value=True), \
                     patch.object(firstboot_mod, 'secure_dir', return_value=True), \
                     patch.object(firstboot_mod, '_apply_item') as apply:
                    self.assertEqual(firstboot_mod._run_bundle_v2(root, folder), 1)
                    apply.assert_not_called()
                report = json.loads((state.parent / 'enrollment-status.json').read_text())
                self.assertEqual(report['overall'], 'partial')
                self.assertFalse((folder / 'wifi.nmconnection').exists())

    def test_identity_file_cannot_skip_erase_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            data = root / 'identity.json'
            data.write_text(json.dumps({'unattended_single_disk': True}))
            cmd = [sys.executable, str(ROOT / 'builder/collect.py'), '--stage', str(root / 'stage'),
                   '--identity-file', str(data)]
            reply = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True)
            self.assertNotEqual(reply.returncode, 0)
            self.assertIn('Cancelled unattended', reply.stderr)
            self.assertFalse((root / 'stage').exists())

    def test_guide_omits_freeform_metadata(self):
        guide = enr.render_revoke_md({'version': 2, 'box_id': 'cs-demo',
                                      'items': {'wifi': {'key_title': 'SYNTHETIC_METADATA'}}})
        self.assertNotIn('SYNTHETIC_METADATA', guide)

    def test_policy_is_owner_specific_and_handles_permission_denial(self):
        from codeswarm_identity import passwordless_owner
        with tempfile.TemporaryDirectory() as tmp:
            grant = Path(tmp) / 'marker'
            self.assertFalse(passwordless_owner(grant))
            grant.write_text('testowner\n')
            with patch('pwd.getpwuid', return_value=SimpleNamespace(pw_name='testowner')):
                self.assertTrue(passwordless_owner(grant))
            with patch('pwd.getpwuid', return_value=SimpleNamespace(pw_name='another')):
                self.assertFalse(passwordless_owner(grant))
            with patch.object(Path, 'read_text', side_effect=PermissionError):
                self.assertIsNone(passwordless_owner(grant))

    def test_sudo_password_is_never_mixed_with_admin_command(self):
        payload = {'action': 'updates', 'subaction': 'check'}
        for password in ('', 'synthetic'):
            def run(args, input, stdout, **kwargs):
                self.assertEqual(input, b'synthetic\n' if password else b'')
                self.assertIn('-S' if password else '-n', args)
                self.assertIn('-k', args)
                self.assertEqual(json.loads(stdout.recv(16384)), payload)
                stdout.sendall(b'{"ok":true}\n')
                return SimpleNamespace(returncode=0)
            stream = io.BytesIO(json.dumps([password, payload]).encode())
            with patch.object(settings_admin.os, 'geteuid', return_value=1001), \
                 patch.object(sys, 'stdin', SimpleNamespace(buffer=stream)), \
                 patch.object(settings_admin.subprocess, 'run', side_effect=run):
                self.assertTrue(settings_admin.broker()['ok'])

    def test_remote_health_requires_all_units(self):
        remote = load_script('health_check', 'product/code-swarm-remote-helper')
        for lines in ([b'active'], [b'active'] * 3 + [b'inactive'], [b'active'] * 4):
            response = SimpleNamespace(returncode=0, stdout=b'\n'.join(lines))
            with patch.object(remote.subprocess, 'run', return_value=response):
                self.assertEqual(remote.services_active(), lines == [b'active'] * 4)

    def test_unmanaged_display_is_refused(self):
        for display in (':1', ':20', ':0', 'localhost:0.0'):
            with patch.dict(os.environ, {'DISPLAY': display}, clear=True), self.assertRaises(ValueError):
                mcp_mod.target_display()

    def test_failed_reinstall_preserves_current_tool_and_blocks_unapproved_redirect(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            dest = root / 'usr/local/bin'
            dest.mkdir(parents=True)
            old = root / 'opt/code-swarm/tools/codex-1'
            old.mkdir(parents=True)
            (old / 'codex').write_text('previous')
            (dest / 'codex').symlink_to(old / 'codex')
            archive = root / 'wrong.tar'
            with tarfile.open(archive, 'w'):
                pass
            with self.assertRaises(ValueError):
                update_tools.apply_tool_update('codex', '1', update_tools.sha256_file(archive),
                                               archive_path=archive, root=root)
            self.assertEqual((dest / 'codex').read_text(), 'previous')
            with self.assertRaises(ValueError):
                update_tools.ApprovedRedirect().redirect_request(None, None, 302, '', {}, 'https://example.org/')

    def test_config_updates_preserve_local_substitutions_and_deletions(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            base, new, target = [root / name for name in ('base', 'new', 'target')]
            for path in (base, new, target):
                path.mkdir()
            for name in ('replaced', 'deleted'):
                (base / name).write_text('old')
                (new / name).write_text('new')
            (target / 'replaced').symlink_to(base / 'replaced')
            plan = cfg_update.plan_update(base, new, target)
            self.assertEqual(plan['kept_local'], ['deleted', 'replaced'])
            self.assertEqual(plan['apply'], [])

    def test_disabled_workflow_persists_across_desktop_save(self):
        workflow = load_script('workflow_pref', 'product/code-swarm-workflow')
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {'XDG_CONFIG_HOME': tmp}):
            settings_mod.save_workflow('t3', ['claude'])
            workflow.set_default('terminal')
            self.assertEqual(settings_mod.read_workflow()['disabled_tools'], ['claude'])
            self.assertFalse(workflow.available('claude'))


if __name__ == '__main__':
    unittest.main()

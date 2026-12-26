"""Setup persistence and truthful status; no desktop or privileged helpers needed."""
from pathlib import Path
import runpy
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'product'))
home = runpy.run_path(str(ROOT / 'product/code-swarm-home'))


class SetupTests(unittest.TestCase):
    def test_missing_corrupt_and_out_of_range_progress_restarts(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'setup.json'
            self.assertEqual(home['read_setup'](path), 0)
            for data in ('broken', '[]', '{"step":99}', '{"step":true}', '{"step":-1}'):
                path.write_text(data)
                self.assertEqual(home['read_setup'](path), 0)

    def test_resume_and_finish_are_local_progress_only(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state/setup.json'
            for step in range(len(home['STEPS']) + 1):
                home['save_setup'](step, path)
                self.assertEqual(home['read_setup'](path), step)
                self.assertEqual(path.stat().st_mode & 0o777, 0o600)
                self.assertNotIn('authenticated', path.read_text())
            with self.assertRaises(ValueError): home['save_setup'](-1, path)

    def test_service_error_is_unknown_not_stopped(self):
        with patch('subprocess.run', side_effect=OSError):
            self.assertEqual(home['service_status']('example'), 'Status unavailable')
            self.assertEqual(home['services_status'](['a', 'b']), ['Status unavailable', 'Status unavailable'])
        import subprocess
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, 'active\ninactive\n')) as run_cmd:
            self.assertEqual(home['services_status'](['a', 'b']), ['Service running', 'Stopped'])
            run_cmd.assert_called_once()

    def test_package_contains_theme_and_all_consumers(self):
        stage = runpy.run_path(str(ROOT / 'packaging/build-deb.py'))['stage']
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            stage(root, '0.4.0')
            for name in ('codeswarm_ui.py', 'codeswarm_identity.py', 'code-swarm-home', 'code-swarm-workflow', 'code-swarm-name', 'code-swarm-connect', 'code-swarm-desktop-setup', 'code-swarm-updates'):
                self.assertTrue((root / 'usr/local/bin' / name).exists(), name)

    def test_service_feedback_reports_failure_without_opening_window(self):
        import queue
        import subprocess
        from types import SimpleNamespace
        from unittest.mock import Mock
        app = home['Home'].__new__(home['Home'])
        app.preview = False
        app.notice = Mock()
        app.service_events = queue.Queue()
        def immediate(target, **kwargs):
            return SimpleNamespace(start=target)
        with patch('threading.Thread', side_effect=immediate), patch('subprocess.run', return_value=subprocess.CompletedProcess([], 1)), patch('subprocess.Popen') as window:
            app.launch(['systemctl', '--user', 'stop', 'example'])
            self.assertEqual(app.service_events.get_nowait(), (False, None))
            window.assert_not_called()

class RemoteFirstTests(unittest.TestCase):
    def test_old_unfinished_progress_revisits_network(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'setup.json'
            for old, new in enumerate((0, 1, 1, 1, 5)):
                path.write_text('{"version":1,"step":%d}' % old)
                self.assertEqual(home['read_setup'](path), new)

    def test_autostart_waits_for_finished_guide_but_manual_launch_works(self):
        import codeswarm_setup
        from unittest.mock import Mock
        workflow = runpy.run_path(str(ROOT / 'product/code-swarm-workflow'))
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'setup.json'
            with patch.object(codeswarm_setup, 'state_path', return_value=path), patch('sys.argv', ['workflow', 'autostart']), patch('subprocess.Popen') as launch:
                workflow['main']()
                launch.assert_not_called()
                codeswarm_setup.save_setup(3)
                workflow['main']()
                launch.assert_not_called()
                codeswarm_setup.save_setup(5)
                workflow['main']()
                launch.assert_called_once()
        self.assertEqual([s[3] for s in home['STEPS']], ['code-swarm-name', 'code-swarm-network', 'code-swarm-connect', 'code-swarm-desktop-setup', 'code-swarm-workflow'])

    def test_continue_requires_connection_but_skip_stays_available(self):
        from unittest.mock import Mock
        app = home['Home'].__new__(home['Home'])
        app.preview = False; app.step = 2; app.connected = False
        app.notice = Mock(); app.advance = Mock(); app.desktop_url = Mock()
        app.continue_setup(); app.advance.assert_not_called()
        app.connected = True; app.continue_setup(); app.advance.assert_called_once()
        app.advance.reset_mock(); app.step = 3; app.desktop_url.get.return_value = ''
        app.continue_setup(); app.advance.assert_not_called()
        app.desktop_url.get.return_value = 'https://synthetic.example.ts.net/'
        app.continue_setup(); app.advance.assert_called_once()

    def test_remote_link_requires_fresh_connected_state(self):
        import subprocess
        from types import SimpleNamespace
        with patch('subprocess.run', return_value=subprocess.CompletedProcess([], 0, '{"BackendState":"Running"}')), patch.object(Path, 'read_text', return_value='{"state":"on","url":"https://synthetic.example.ts.net/"}'), patch.object(Path, 'stat', return_value=SimpleNamespace(st_mtime=100)), patch('time.time', return_value=110):
            self.assertEqual(home['connection_status']()[3], 'https://synthetic.example.ts.net/')
            with patch('time.time', return_value=200):
                self.assertEqual(home['connection_status']()[3], '')
            with patch('subprocess.run', side_effect=OSError):
                self.assertEqual(home['connection_status']()[3], '')
            with patch.object(Path, 'read_text', return_value='{"state":"on","url":"https://example.com/"}'):
                self.assertEqual(home['connection_status']()[3], '')

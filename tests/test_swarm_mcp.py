"""Synthetic controller, Settings, T3 and maintenance boundaries. No real accounts."""
import http.client
import http.server
import io
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from unittest.mock import patch
import zipfile

from fleet import contract, mcp, worker

ROOT = Path(__file__).resolve().parents[1]
HOST = 'alpha.example.ts.net'
KEY = 'synthetic-local-key'
SHA = 'a' * 40
TID = 'mcp:abc-123'
RUN = 'run:thread:mcp%3Aabc-123:ordinal:1'
TASK = dict(request_id='review_01', task='Synthetic review', project='demo', commit=SHA)
ROW = dict(threadId=TID, latestRunId=RUN, title='Private title', status='completed')


class TestFleet(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.worker = worker.Worker(self.root)
        self.policy = dict(key=KEY, projects={'demo': '/synthetic/repo'},
                           scopes=['observe', 'dispatch', 'drain', 'results', 'screens', 'maintenance'])
        contract.save(self.worker.access, self.policy)
        self.controller = mcp.Controller(self.root)

    def call(self, name, **args):
        return self.worker.call(KEY, name, args)

    def test_worker_credential_and_scope(self):
        with self.assertRaises(contract.Refused):
            self.worker.call('wrong', 'list_jobs', {})
        self.policy['scopes'] = ['observe']
        contract.save(self.worker.access, self.policy)
        for name, args in [('dispatch_task', TASK), ('resume_worker', {}), ('reboot_worker', {'request_id':'fake_123'}),
                           ('list_workspaces', {}), ('shell', {}), ('worker_capabilities', {'worker': HOST})]:
            with self.assertRaises(contract.Refused):
                self.call(name, **args)
        self.worker.access.chmod(0o644)
        with self.assertRaises(contract.Refused):
            self.call('worker_capabilities')
        self.worker.access.unlink()
        with self.assertRaises(contract.Refused):
            self.call('worker_capabilities')

    def test_dispatch_and_result_ownership(self):
        result = {'thread': ROW, 'messages': [{'role': 'assistant', 'text': 'Done', 'runId': RUN}]}
        receipt = dict(threadId=TID, runId=RUN)
        with patch.object(worker, 'head', return_value=SHA), patch.object(
                worker, 't3', side_effect=[receipt, [ROW], [ROW], result, [ROW], result]) as cli:
            self.assertEqual(self.call('dispatch_task', **TASK)['status'], 'submitted')
            self.assertEqual(self.call('dispatch_task', **TASK)['status'], 'completed')
            cmd = cli.call_args_list[0]
            self.assertEqual(cmd.args[:3], ('start', '/synthetic/repo', '-'))
            self.assertEqual(cmd.args[-2:], ('--worktree', SHA))
            self.assertEqual(cmd.kwargs['prompt'], TASK['task'].encode())
            self.assertNotIn(TASK['task'], self.worker.journal.read_text())
            with self.assertRaises(contract.Refused):
                self.call('dispatch_task', **dict(TASK, task='Different task'))
            reply = self.call('task_result', request_id=TASK['request_id'])
            self.assertEqual(reply['untrusted_result'], 'Done')
            self.assertNotIn('Private title', str(reply))
            result['messages'][0]['runId'] = 'other'
            with self.assertRaises(contract.Refused):
                self.call('task_result', request_id=TASK['request_id'])

    def test_timeout_reconciliation_and_drain_survive_restart(self):
        with patch.object(worker, 'head', return_value=SHA), patch.object(
                worker, 't3', side_effect=subprocess.TimeoutExpired('synthetic', 5)):
            self.assertEqual(self.call('dispatch_task', **TASK)['status'], 'unknown')
        self.call('drain_worker')
        self.worker = worker.Worker(self.root)
        title = contract.private_read(self.worker.journal)['requests']['review_01']['title']
        with patch.object(worker, 't3', return_value=[dict(ROW, title=title, waitingForInput=True)]) as cli:
            self.assertEqual(self.call('dispatch_task', **TASK)['status'], 'needs_input')
            self.assertEqual(cli.call_args.args[0], 'list')
            self.assertTrue(self.call('list_jobs')['drained'])
            with self.assertRaises(contract.Refused):
                self.call('open_workspace', request_id='screen_01')
            with self.assertRaises(contract.Refused):
                self.call('dispatch_task', **dict(TASK, request_id='review_02'))
        self.assertFalse(self.call('resume_worker')['drained'])

    def test_closed_arguments_and_commit(self):
        with patch.object(worker, 'head', return_value='b'*40), patch.object(worker, 't3') as cli:
            for change in ({}, {'project': '../path'}, {'project': 'another'}, {'provider': 'codex'},
                           {'model': '--version', 'provider': 'codex'}, {'argv': ['foo']}, {'task': ''}):
                with self.assertRaises(contract.Refused):
                    self.call('dispatch_task', **dict(TASK, **change))
            cli.assert_not_called()
        with patch.object(worker, 'head', return_value=SHA), patch.object(
                worker, 't3', side_effect=worker.NoDefaultModel()):
            self.assertEqual(self.call('dispatch_task', **TASK)['status'], 'model_required')

    def test_screen_isolation(self):
        with patch.object(worker, 'spaces', return_value=[
                dict(id='sp-12345678', label='Human', display=':20', geometry='800x600')]), \
                patch.object(worker, 'execute') as execute:
            for sid in ['sp-12345678', ':0', 'sp-99999999']:
                with self.assertRaises(contract.Refused):
                    self.call('workspace_screenshot', space_id=sid)
            execute.assert_not_called()
            self.call('open_workspace', request_id='screen_123')
            label = contract.private_read(self.worker.journal)['requests']['screen_123']['label']
            with patch.object(worker, 'spaces', return_value=[dict(id='sp-12345678', label=label, display=':0')]):
                self.assertEqual(self.call('list_workspaces')['screens'], [])

    def test_owner_approval_and_expiry(self):
        with patch('builtins.print'), patch('subprocess.call', return_value=0) as admin, patch.object(worker, 'spaces', return_value=[]), \
                patch.object(worker, 't3', return_value=[]), patch('builtins.input', return_value='reboot'):
            with self.assertRaises(contract.Refused):
                self.call('reboot_worker', request_id='reboot_01')
            self.call('drain_worker')
            self.assertEqual(self.call('reboot_worker', request_id='reboot_01')['status'], 'awaiting_owner')
            with self.assertRaises(contract.Refused):
                self.call('approve', request_id='reboot_01')
            with patch.object(worker, 'spaces', return_value=[{}]), self.assertRaises(contract.Refused):
                self.worker.approve('reboot_01')
            with patch.object(worker, 't3', return_value=[dict(ROW, status='running')]), self.assertRaises(contract.Refused):
                self.worker.approve('reboot_01')
            admin.assert_not_called()
            self.worker.approve('reboot_01')
            admin.assert_called_once_with(['/usr/bin/sudo', '/usr/bin/systemctl', 'reboot'])
            with self.assertRaises(contract.Refused):
                self.worker.approve('reboot_01')
            self.call('update_worker', request_id='update_01', operation='t3')
            with patch('time.time', return_value=time.time()+1000):
                self.assertEqual(self.call('maintenance_status', request_id='update_01')['status'], 'expired')
                with self.assertRaises(contract.Refused):
                    self.worker.approve('update_01')

    def test_grant_rotation_revokes_prior_requests_and_screens(self):
        self.call('update_worker', request_id='maintenance01', operation='t3')
        contract.save(self.worker.access, dict(self.policy, key='rotated-local'))
        with self.assertRaises(contract.Refused):
            self.call('list_jobs')
        with self.assertRaises(contract.Refused):
            self.worker.call('rotated-local', 'maintenance_status', {'request_id': 'maintenance01'})
        with self.assertRaises(contract.Refused):
            self.worker.approve('maintenance01')

    def test_settings_route_checks_both_grant_and_csrf(self):
        settings = runpy.run_path(str(ROOT/'product/code-swarm-settings'))
        state = settings['SettingsState'](self.root)
        with http.server.HTTPServer(('127.0.0.1', 0), None) as server:
            server.RequestHandlerClass = settings['make_handler'](state, server.server_port)
            thread = threading.Thread(target=server.serve_forever, args=(.02,), daemon=True)
            thread.start()
            try:
                def send(method, headers):
                    conn = http.client.HTTPConnection(*server.server_address, timeout=3)
                    conn.request(method, '/settings/api/fleet', json.dumps(dict(tool='drain_worker', arguments={})), headers)
                    response = conn.getresponse()
                    body = json.loads(response.read())
                    conn.close()
                    return response.status, body
                headers = {'X-CodeSwarm-Key': KEY}
                self.assertEqual(send('GET', {})[0], 403)
                code, challenge = send('GET', headers)
                self.assertEqual(code, 200)
                self.assertEqual(set(challenge), {'schema', 'csrf_token'})
                self.assertEqual(send('POST', headers)[0], 403)
                csrf = {'X-CodeSwarm-CSRF': challenge['csrf_token']}
                self.assertIn('error', send('POST', csrf)[1])
                self.assertFalse(self.worker.journal.exists())
                self.assertTrue(send('POST', {**headers, **csrf})[1]['result']['drained'])
            finally:
                server.shutdown()
                thread.join()

    def test_controller_excludes_unenrolled_and_does_not_forward_on_identity_change(self):
        contract.save(self.controller.directory/'north.json', dict(host=HOST, peer='expected', basic='private', key=KEY))
        with patch.object(mcp, 'peers', return_value={HOST: {'ID':'changed'}, 'other.example.ts.net': {}}), \
                patch.object(mcp, 'remote') as remote:
            rows = self.controller.call('list_workers', {})['workers']
            self.assertEqual(len(rows), 1)
            self.assertNotIn('private', str(rows))
            self.assertEqual(rows[0]['transport'], 'unknown')
            with self.assertRaises(contract.Refused):
                self.controller.call('worker_capabilities', dict(worker='north'))
            remote.assert_not_called()

    def test_ranking_requires_fresh_headroom_and_honors_hold(self):
        row = dict(expires_at=time.time()+60, transport='online', t3='running', telemetry='fresh', maintenance='unknown',
                   resources=dict(memory_available_mib=8192, disk_free_gib=20))
        cases = {'north': row, 'west': dict(row, maintenance='local hold'), 'east': dict(row, telemetry='stale')}
        grant = dict(scopes=['dispatch'], drained=False, projects={'demo': SHA})
        with patch.object(mcp, 'remote', return_value=grant), \
             patch.object(self.controller, 'inventory', return_value={k:(dict(v, worker=k), True) for k,v in cases.items()}):
            candidates = self.controller.call('recommend_workers', dict(min_memory_mib=8192))['candidates']
            self.assertEqual([c['worker'] for c in candidates], ['north'])
            self.assertFalse(self.controller.call('recommend_workers', dict(min_disk_gib=21))['candidates'])

            self.assertFalse(self.controller.call('recommend_workers', dict(project='demo', commit='b'*40))['candidates'])
            grant['drained'] = True
            self.assertFalse(self.controller.call('recommend_workers', {})['candidates'])

    def test_transport_exact_route_and_csrf(self):
        pair = dict(host=HOST, basic='private', key=KEY)
        def reply(data):
            stream = io.BytesIO(json.dumps(data).encode())
            stream.status = 200
            return stream
        with patch.object(mcp.server, '_opener') as opener:
            client = opener.return_value.open
            client.side_effect = [reply(dict(schema=1, csrf_token='nonce')), reply({'result':{'checks':[]}})]
            self.assertEqual(mcp.remote(pair, 'worker_diagnostics', {}), {'checks':[]})
            sent = client.call_args.args[0]
            self.assertEqual(sent.full_url, 'https://' + HOST + '/settings/api/fleet')
            self.assertEqual(sent.get_header('X-codeswarm-csrf'), 'nonce')
            self.assertNotIn(KEY.encode(), sent.data)
            for host in ('localhost', 'invalid', 'alpha.example.ts.net@evil.org', 'alpha.example.ts.net:8443'):
                with self.assertRaises(contract.Refused):
                    mcp.remote(dict(pair, host=host), 'worker_diagnostics', {})
            self.assertEqual(client.call_count, 2)

    def test_discovery_and_notifications_do_not_execute(self):
        req = dict(method='tools/call', jsonrpc='2.0', params=dict(name='drain_worker', arguments={'worker':'north'}))
        with patch.object(self.controller, 'call') as call:
            self.assertIsNone(mcp.rpc(req, self.controller))
            call.assert_not_called()
        result = mcp.rpc(dict(req, id=1, method='server/discover'), self.controller)['result']
        self.assertIn('2026-07-28', result['supportedVersions'])
        self.assertEqual(result['resultType'], 'complete')

    def test_release_artifacts_and_stdio(self):
        runpy.run_path(str(ROOT/'packaging/build-mcp.py'))['build'](self.root)
        archive = self.root/'codeswarm-mcp.pyz'
        with zipfile.ZipFile(self.root/'codeswarm-skill.zip') as skill:
            self.assertIn('codeswarm/SKILL.md', skill.namelist())
        messages = [dict(id=1, method='initialize', params=dict(protocolVersion='2025-11-25')),
                    dict(method='notifications/initialized'), dict(id=2, method='tools/list'),
                    dict(id=3, method='tools/call', params={'name':'list_workers'}),
                    dict(id=4, method='tools/call', params={'name':'unknown'})]
        raw = ''.join(json.dumps(dict(msg, jsonrpc='2.0'))+'\n' for msg in messages)
        proc = subprocess.run([sys.executable, str(archive)], input=raw, text=True, capture_output=True,
                              env=dict(os.environ, HOME=str(self.root)), check=True, timeout=10)
        init, listing, empty, error = map(json.loads, proc.stdout.splitlines())
        self.assertEqual(init['result']['protocolVersion'], '2025-11-25')
        self.assertEqual({tool['name'] for tool in listing['result']['tools']}, set(contract.TOOLS))
        self.assertEqual(empty['result']['structuredContent']['workers'], [])
        self.assertEqual(error['error']['code'], -32602)

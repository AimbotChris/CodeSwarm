"""Opt-in Settings actions. No remote argv, shell, arbitrary thread or path access."""
from contextlib import contextmanager
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import tempfile
import time

from .contract import COMMIT, Refused, SPACE, private_read, save, validate

TERMINAL = {'failed', 'completed', 'cancelled', 'interrupted', 'rolled_back'}
SCOPES = {'dispatch_task': 'dispatch', 'task_result': 'results',
          'drain_worker': 'drain', 'resume_worker': 'drain',
          'update_worker': 'maintenance', 'reboot_worker': 'maintenance',
          'maintenance_status': 'maintenance', 'open_workspace': 'screens',
          'list_workspaces': 'screens', 'close_workspace': 'screens',
          'workspace_screenshot': 'screens'}


class NoDefaultModel(Refused):
    pass


def execute(argv, *, prompt=None, env=None, limit=2**21, timeout=35):
    # Keep CLI logs, prompts and provider errors out of HTTP responses.
    with tempfile.TemporaryFile() as output, tempfile.TemporaryFile() as errors:
        result = subprocess.run(argv, input=prompt or b'', stdout=output, stderr=errors,
                                timeout=timeout, env=env)
        if result.returncode:
            errors.seek(0)
            if b'the project has no default model' in errors.read(2048):
                raise NoDefaultModel('No project default. Select a provider and model together.')
        if result.returncode or output.tell() > limit:
            raise Refused('Worker command failed or exceeded its output limit. Check the worker locally.')
        output.seek(0)
        return output.read().decode()


def t3(*args, prompt=None):
    # The Settings service has a small memory budget. Run just this fixed CLI
    # in a short-lived, unprivileged unit, with the user manager's environment.
    return json.loads(execute(['/usr/bin/systemd-run', '--user', '--quiet', '--pipe', '--wait',
                               '--collect', '-p', 'RuntimeMaxSec=32', '-p', 'NoNewPrivileges=yes',
                               '/usr/local/bin/t3', 'thread', *args, '--json'], prompt=prompt))


def head(path):
    try:
        value = execute(['/usr/bin/git', '-C', path, 'rev-parse', '--verify', 'HEAD^{commit}'], timeout=3).strip()
        if re.fullmatch(COMMIT['pattern'], value):
            return value
    except (Refused, OSError, subprocess.SubprocessError):
        pass
    return None


def spaces():
    return json.loads(execute(['/usr/local/bin/code-swarm-space', 'list', '--json'], timeout=7))


def status(row):
    if row.get('movedTo'):
        return 'moved'
    if row.get('waitingForInput') or row.get('pendingRequestCount'):
        return 'needs_input'
    if row.get('pendingBackgroundTasks') or row.get('blockedOnThreadWait'):
        return 'background'
    value = row.get('status')
    return value if value in TERMINAL | {'idle', 'running', 'queued', 'starting'} else 'unknown'


class Worker:
    def __init__(self, home, doctor=None):
        self.directory = Path(home) / '.config/code-swarm/fleet-worker'
        self.access = self.directory / 'access.json'
        self.journal = self.directory / 'journal.json'
        self.doctor = doctor

    @contextmanager
    def locked(self):
        self.directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        with (self.directory / 'worker.lock').open('a') as lock:
            try:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            except BlockingIOError:
                raise Refused('Worker is handling another request. Check status before retrying.') from None
            self.state = (private_read(self.journal) if self.journal.exists()
                          else dict(drained=False, requests={}))
            yield

    def persist(self):
        save(self.journal, self.state)

    def policy(self, key):
        if not self.access.is_file():
            raise Refused('Fleet control is disabled on the worker.')
        policy = private_read(self.access)
        if not isinstance(key, str) or not key.isascii() or not secrets.compare_digest(policy['key'], key):
            raise Refused('Worker access denied.')
        return policy

    def grant(self, policy):
        self.projects = policy['projects']
        self.generation = hashlib.sha256(policy['key'].encode()).hexdigest()
        self.records = {rid: entry for rid, entry in self.state['requests'].items()
                        if entry['generation'] == self.generation}

    def call(self, key, name, args):
        validate(name, args, remote=True)
        with self.locked():
            policy = self.policy(key)
            if SCOPES.get(name, 'observe') not in policy['scopes']:
                raise Refused('This operation is outside the worker grant.')
            self.grant(policy)
            if 'project' in args and args['project'] not in self.projects:
                raise Refused('Project is not enabled on this worker.')
            if name == 'worker_capabilities':
                return dict(scopes=policy['scopes'], drained=self.state['drained'],
                            tools=[x for x in ('t3', 'codex', 'claude', 'opencode', 'git', 'code-swarm-space')
                                   if shutil.which(x)], provider_login='unknown',
                            projects={alias: head(path) for alias, path in self.projects.items()})
            if name == 'worker_diagnostics':
                return {'checks': [{'name': c['name'], 'status': c['status']}
                                   for c in self.doctor()['checks']
                                   if c['name'] in ('disk', 'memory', 't3', 'tailscale', 'agent-mode',
                                                    'toolchain', 'screens', 'enrollment')
                                   and c['status'] in ('ok', 'warn', 'info', 'fail', 'unknown')]}
            if name in ('drain_worker', 'resume_worker'):
                self.state['drained'] = name == 'drain_worker'
                self.persist()
                return dict(drained=self.state['drained'], coverage='MCP dispatch and new screens only')
            if name == 'list_jobs':
                return self.jobs(args.get('project'), args.get('offset', 0))
            if name in ('task_status', 'task_result'):
                return self.task(args['request_id'], name == 'task_result')
            if name in ('close_workspace', 'workspace_screenshot', 'list_workspaces'):
                return self.screen(name, args.get('space_id'))
            if name == 'maintenance_status':
                return self.maintenance(args['request_id'])
            return self.reserve(name, args)

    def reserve(self, name, args):
        rid = args['request_id']
        requests = self.state['requests']
        digest = hashlib.sha256(json.dumps([name, args], sort_keys=True).encode()).hexdigest()
        if rid in requests:
            saved = requests[rid]
            if rid not in self.records or saved['digest'] != digest:
                raise Refused('Request ID already used for different arguments.')
            if name == 'dispatch_task':
                return self.task(rid, False)
            if name == 'open_workspace':
                return self.find_screen(rid)
            return self.maintenance(rid)
        record = dict(generation=self.generation, digest=digest, action=name, created=int(time.time()), status='unknown')
        if name in ('dispatch_task', 'open_workspace'):
            if self.state['drained']:
                raise Refused('Worker is drained. New tasks and screens are blocked.')
            if name == 'dispatch_task':
                project = self.projects[args['project']]
                if head(project) != args['commit']:
                    raise Refused('Project HEAD differs or is unavailable. Refresh worker_capabilities.')
                record.update(project=args['project'], commit=args['commit'],
                              title='CodeSwarm-' + secrets.token_hex(12))
            else:
                record['label'] = 'fleet-' + secrets.token_hex(12)
        else:
            operation = args.get('operation', 'reboot')
            if operation in ('reboot', 'apt-install') and not self.state['drained']:
                raise Refused('Drain the worker before requesting a disruptive operation.')
            record.update(operation=operation, status='awaiting_owner', expires=int(time.time()) + 900)
        # Record before contacting T3. A lost receipt can never launch a duplicate.
        requests[rid] = self.records[rid] = record
        self.persist()
        if name == 'dispatch_task':
            cmd = ['start', project, '-', '--title', record['title'], '--worktree', args['commit']]
            if 'provider' in args:
                cmd.extend(['--provider', args['provider'], '--model', args['model']])
            try:
                reply = t3(*cmd, prompt=args['task'].encode())
                if not isinstance(reply, dict) or not valid_id(reply.get('threadId')):
                    raise ValueError()
                record.update(thread=reply['threadId'], run=reply.get('runId'), status='submitted')
                self.persist()
                return self.summary(rid, record, 'submitted')
            except NoDefaultModel:
                record['status'] = 'model_required'
                self.persist()
                return self.summary(rid, record, 'model_required')
            except (ValueError, Refused, OSError, subprocess.SubprocessError):
                return dict(request_id=rid, status='unknown', next='Check task_status with this ID. Do not resubmit.')
        if name == 'open_workspace':
            execute(['/usr/local/bin/code-swarm-space', 'create', '--label', record['label'], '--json'])
            return self.find_screen(rid)
        return self.maintenance(rid)

    def summary(self, rid, record, state):
        return dict(request_id=rid, project=record['project'], commit=record['commit'],
                    thread_id=record.get('thread'), status=state)

    def threads(self, project):
        rows = t3('list', '--project', self.projects[project])
        if not isinstance(rows, list) or any(not isinstance(r, dict) or not valid_id(r.get('threadId')) for r in rows):
            raise Refused('T3 returned an unsupported thread list.')
        return rows

    def reconcile(self, record, rows):
        if record['status'] == 'model_required':
            return 'model_required'
        if not record.get('thread'):
            matches = [r for r in rows if r.get('title') == record['title']]
            if len(matches) != 1:
                return 'unknown'
            record['thread'] = matches[0]['threadId']
            self.persist()
        row = next((r for r in rows if r['threadId'] == record['thread']), None)
        if not row or (record.get('run') and row.get('latestRunId') != record['run']):
            return 'unknown'
        return status(row)

    def jobs(self, project, offset):
        results, counts = [], {}
        for alias in ([project] if project else self.projects):
            try:
                rows = self.threads(alias)
            except (Refused, OSError, ValueError, subprocess.SubprocessError):
                counts[alias] = None
                rows = []
            else:
                counts[alias] = {}
                for row in rows:
                    state = status(row)
                    counts[alias][state] = counts[alias].get(state, 0) + 1
            for rid, item in self.records.items():
                if item.get('project') == alias:
                    results.append((item['created'], self.summary(rid, item, self.reconcile(item, rows))))
        results.sort(key=lambda x: x[0], reverse=True)
        return dict(coverage='Top-level T3 in approved projects only. Other activity unknown.',
                    counts=counts, drained=self.state['drained'], jobs=[r for _, r in results[offset:offset+50]],
                    next_offset=offset+50 if len(results) > offset+50 else None)

    def task(self, rid, result):
        record = self.records.get(rid, {})
        if record.get('project') not in self.projects:
            raise Refused('No accessible dispatch with this ID.')
        state = self.reconcile(record, self.threads(record['project']))
        summary = self.summary(rid, record, state)
        if result:
            if state != 'completed' or not valid_id(record.get('run')):
                raise Refused('No verified completed run. Inspect this task in T3.')
            reply = t3('show', record['thread'], '--messages', '1')
            row = reply['thread']
            message = reply['messages'][-1]
            if (row['threadId'] != record['thread'] or status(row) != 'completed'
                    or row['latestRunId'] != record['run'] or message.get('runId') != record['run']
                    or message.get('role') != 'assistant' or not isinstance(message.get('text'), str)):
                raise Refused('Final response did not match the original run.')
            summary.update(untrusted_result=message['text'][:12000], truncated=len(message['text']) > 12000)
        return summary

    def owned(self):
        labels = {r['label']: rid for rid, r in self.records.items() if 'label' in r}
        return {s['id']: (labels[s['label']], s) for s in spaces()
                if s.get('label') in labels and re.fullmatch(SPACE['pattern'], s['id'])
                and re.fullmatch(r':[2-4][0-9]', s['display'])}

    def find_screen(self, rid):
        for sid, (owner, screen) in self.owned().items():
            if rid == owner:
                return dict(request_id=rid, space_id=sid, geometry=screen['geometry'], status='open')
        return dict(request_id=rid, status='closed_or_unknown')

    def screen(self, name, sid):
        owned = self.owned()
        if name == 'list_workspaces':
            return {'screens': [dict(space_id=k, request_id=r, geometry=s['geometry'])
                                for k, (r, s) in owned.items()]}
        if sid not in owned:
            raise Refused('Only live MCP-created virtual screens are accessible.')
        if name == 'close_workspace':
            execute(['/usr/local/bin/code-swarm-space', 'close', sid])
            return dict(space_id=sid, closed=sid not in self.owned())
        screen = owned[sid][1]
        env = dict(os.environ, DISPLAY=screen['display'], XAUTHORITY=screen['xauthority'], CODE_SWARM_SPACE_ID=sid)
        request = dict(jsonrpc='2.0', id=1, method='tools/call', params=dict(name='screenshot', arguments={}))
        reply = json.loads(execute(['/usr/local/bin/code-swarm-desktop-mcp'], env=env, limit=8*1024**2,
                                   prompt=(json.dumps(request)+'\n').encode()))
        return {'png': reply['result']['content'][0]['data']}

    def maintenance(self, rid):
        item = self.records.get(rid, {})
        if 'operation' not in item:
            raise Refused('Unknown maintenance request.')
        if item['status'] == 'awaiting_owner' and time.time() >= item['expires']:
            item['status'] = 'expired'
            self.persist()
        return dict(request_id=rid, operation=item['operation'], status=item['status'], expires=item['expires'])

    def approve(self, rid):
        # Only the worker's local interactive command can enter this method.
        with self.locked():
            policy = private_read(self.access)
            self.grant(policy)
            request = self.maintenance(rid)
            if 'maintenance' not in policy['scopes'] or request['status'] != 'awaiting_owner':
                raise Refused('Request has expired or is no longer pending.')
            action = request['operation']
            print(f'Local maintenance on {os.uname().nodename}: {action} ({rid})')
            if input('Verify all work is safe to interrupt. Type the operation to approve: ') != action:
                raise Refused('Cancelled.')
            if action in ('reboot', 'apt-install'):
                if not self.state['drained'] or spaces():
                    raise Refused('Drain the worker and close all virtual screens first.')
                for alias in self.projects:
                    if any(status(r) not in TERMINAL | {'idle'} for r in self.threads(alias)):
                        raise Refused('Active, blocked or unknown T3 work in an approved project.')
            if self.maintenance(rid)['status'] != 'awaiting_owner':
                raise Refused('Request expired.')
            item = self.records[rid]
            item['status'] = 'execution_unknown'
            self.persist()
            cmd = {'reboot': ['/usr/bin/systemctl', 'reboot'],
                   't3': ['/usr/bin/systemctl', 'start', 'code-swarm-t3-update.service']}.get(action)
            if cmd is None:
                cmd = ['/usr/local/libexec/code-swarm-update-helper', action.removeprefix('apt-')]
            rc = subprocess.call(['/usr/bin/sudo', *cmd])
            item['status'] = 'failed' if rc else 'command_returned'
            self.persist()
            return self.maintenance(rid)


def valid_id(value):
    # Native T3 IDs include mcp:UUID and run:thread:mcp%3A...:ordinal:N.
    return isinstance(value, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.:%-]{0,255}', value) is not None

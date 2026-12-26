#!/usr/bin/env python3
"""CodeSwarm Studio — local web-based onboarding, bundle collector, ISO remasterer, and USB flasher.

Loopback-only (127.0.0.1), CSRF-protected, stdlib-only. Secrets stay strictly in memory
or mode-0700/0600 staging paths outside the repository and are wiped after packing.
"""
import argparse
from datetime import datetime, timezone
import http.server
import json
import os
from pathlib import Path
import platform
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.parse
import webbrowser

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'builder'))
import collect as collector
import enrollment as enr
import recipe as recipe_mod

if platform.system() == 'Darwin':
    import mac as mac_builder

UI_DIR = Path(__file__).resolve().parent / 'ui'
DEFAULT_OUT_BASE = Path.home() / 'CodeSwarm-Builds'


def _cmd_out(args, timeout=4):
    try:
        r = subprocess.run(args, capture_output=True, text=True, timeout=timeout)
        return r.stdout.strip() if r.returncode == 0 else ''
    except (OSError, subprocess.SubprocessError):
        return ''


def detect_timezone():
    tz = os.environ.get('TZ', '').strip()
    if tz and re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){0,2}', tz):
        return tz
    localtime = Path('/etc/localtime')
    try:
        resolved = str(localtime.resolve())
        if 'zoneinfo/' in resolved:
            candidate = resolved.split('zoneinfo/', 1)[1]
            if re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){0,2}', candidate):
                return candidate
    except OSError:
        pass
    return 'UTC'


def discover_ssh_pubkeys():
    ssh_dir = Path.home() / '.ssh'
    found = []
    if ssh_dir.is_dir():
        for p in sorted(ssh_dir.glob('*.pub')):
            if p.is_symlink() or not p.is_file() or p.stat().st_size > 8192:
                continue
            try:
                line = p.read_text(encoding='utf-8').strip().splitlines()[0].strip()
                enr.validate_authorized_keys(line)
                found.append({'file': p.name, 'key': line})
            except (OSError, IndexError, ValueError):
                continue
    return found


def hash_linux_password(password):
    if not isinstance(password, str) or len(password) < 6 or len(password.encode('utf-8')) > 128 or any(c in password for c in '\r\n\x00'):
        raise ValueError('Linux password must be 6–128 bytes without line breaks.')
    return enr.sha512_crypt(password)


def inspect_host():
    system = platform.system()
    machine = platform.machine()
    ram_gib = None
    if system == 'Darwin':
        raw = _cmd_out(['sysctl', '-n', 'hw.memsize'])
        if raw.isdigit():
            ram_gib = round(int(raw) / (1024 ** 3), 1)
    elif Path('/proc/meminfo').is_file():
        try:
            for line in Path('/proc/meminfo').read_text().splitlines():
                if line.startswith('MemTotal:'):
                    ram_gib = round(int(line.split()[1]) / (1024 * 1024), 1)
                    break
        except (OSError, ValueError):
            pass
    try:
        disk_free_gib = round(shutil.disk_usage(Path.home()).free / (1024 ** 3), 1)
    except OSError:
        disk_free_gib = None

    tools = {
        name: bool(shutil.which(name))
        for name in ('limactl', 'qemu-system-x86_64', 'ssh-keygen', 'openssl', 'htpasswd', 'gh', 'claude', 'codex')
    }
    gh_authed = False
    if tools['gh']:
        r = subprocess.run(['gh', 'auth', 'status'], capture_output=True, timeout=4)
        gh_authed = r.returncode == 0

    usb_disks = []
    if system == 'Darwin' and shutil.which('diskutil'):
        try:
            usb_disks = mac_builder.list_external_usb_disks()
        except Exception:
            usb_disks = []

    vm_exists = False
    if system == 'Darwin' and tools['limactl']:
        names = _cmd_out(['limactl', 'list', '--format', '{{.Name}}'], timeout=5).splitlines()
        vm_exists = mac_builder.VM in names

    # Discover recently built ISOs ONLY inside CodeSwarm-owned folders (never recursively walk ~/).
    existing_isos = []
    iso_candidates = []
    if DEFAULT_OUT_BASE.is_dir():
        for pattern in ('*.iso', '*/*.iso', '*/*/*.iso'):
            iso_candidates.extend(DEFAULT_OUT_BASE.glob(pattern))
    for pattern in ('CodeSwarm-*/code-swarm*-amd64.iso',):
        iso_candidates.extend(Path.home().glob(pattern))
    for iso in sorted(set(iso_candidates))[:8]:
        if iso.is_file():
            existing_isos.append(str(iso))

    return {
        'host': {
            'system': system,
            'machine': machine,
            'ram_gib': ram_gib,
            'disk_free_gib': disk_free_gib,
            'can_mac_build': system == 'Darwin' and tools['limactl'] and tools['qemu-system-x86_64'],
            'builder_vm_present': vm_exists,
        },
        'tools': tools,
        'gh_authed': gh_authed,
        'defaults': {
            'username': re.sub(r'[^a-z0-9_-]', '', os.environ.get('USER', 'swarm').lower())[:20] or 'swarm',
            'timezone': detect_timezone(),
            'git_name': _cmd_out(['git', 'config', '--global', 'user.name']),
            'git_email': _cmd_out(['git', 'config', '--global', 'user.email']),
            'output_base': str(DEFAULT_OUT_BASE),
        },
        'ssh_pubkeys': discover_ssh_pubkeys(),
        'usb_disks': usb_disks,
        'existing_isos': existing_isos,
    }


def check_job_destination(body):
    destination = recipe_mod.validate_destination(body.get('destination'))
    recipe = Path(body.get('recipe_path', ''))
    if not recipe.is_file() or recipe.is_symlink():
        raise ValueError('Assemble your recipe in Step 4 first.')
    if recipe_mod.read(recipe).get('destination') != destination:
        raise ValueError('The destination has changed. Assemble a new recipe in Step 4.')
    return recipe


def build_bundle_from_payload(payload, output_base=None):
    """Validate form inputs, mint keys/hashes, pack Bundle v2 + recipe + REVOKE.md."""
    if not isinstance(payload, dict):
        raise ValueError('Invalid onboarding payload.')

    # Validate before creating directories, generating credentials or contacting providers.
    destination = recipe_mod.validate_destination(payload.get('destination'))

    # 1. Validate recipe selections (tools, startup, agent_mode, tuning, enrollment flags).
    tools = payload.get('tools', ['t3', 'codex', 'claude', 'opencode', 'development'])
    startup = payload.get('startup') or ('t3' if 't3' in tools else 'none')
    for flag in ('agent_mode', 'passwordless_sudo', 'unattended_single_disk'):
        if flag in payload and not isinstance(payload[flag], bool):
            raise ValueError('Invalid selection for ' + flag)
    agent_mode = payload.get('agent_mode', False)
    passwordless_sudo = agent_mode or payload.get('passwordless_sudo', False)
    unattended_single_disk = bool(payload.get('unattended_single_disk', False))
    if unattended_single_disk and payload.get('single_disk_confirm') != 'SINGLE-DISK-ERASE':
        raise ValueError('Type SINGLE-DISK-ERASE to confirm unattended single-internal-disk installation.')

    # Output directory strictly outside the Git repository.
    base_dir = Path(output_base or payload.get('output_base') or DEFAULT_OUT_BASE).expanduser().resolve()
    if base_dir == ROOT or ROOT in base_dir.parents:
        raise ValueError('Output directory must be outside the CodeSwarm source repository.')
    base_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    box_id = enr.new_box_id()
    stamp = time.strftime('%Y%m%d-%H%M%S')
    computer_name = (payload.get('computer_name') or '').strip()
    hostname = (payload.get('hostname') or '').strip().lower()
    if not hostname and computer_name:
        hostname = re.sub(r'[^a-z0-9-]+', '-', computer_name.lower()).strip('-')[:32] or box_id
    run_slug = re.sub(r'[^a-z0-9_-]', '', hostname or box_id) or box_id
    out_dir = base_dir / f'{run_slug}-{stamp}'
    out_dir.mkdir(mode=0o700, exist_ok=False)

    # 2. Build validated identity.json.
    ident = {}
    username = (payload.get('username') or '').strip()
    linux_pass = payload.get('linux_password') or ''
    if username:
        ident['username'] = username
    if linux_pass:
        if not username:
            raise ValueError('Enter a Linux username along with the password.')
        ident['password_hash'] = hash_linux_password(linux_pass)
    if hostname:
        ident['hostname'] = hostname
    if computer_name:
        ident['computer_name'] = computer_name
    if (payload.get('timezone') or '').strip():
        ident['timezone'] = payload['timezone'].strip()
    if (payload.get('git_name') or '').strip():
        ident['git_name'] = payload['git_name'].strip()
    if (payload.get('git_email') or '').strip():
        ident['git_email'] = payload['git_email'].strip()
    if agent_mode:
        ident['agent_mode'] = True
        ident['security_updates'] = True
    if passwordless_sudo:
        ident['passwordless_sudo'] = True
    if unattended_single_disk:
        ident['unattended_single_disk'] = True
    if ident:
        ident = enr.validate_identity(ident)

    # 3. Collect and pack Bundle v2 inside a temporary mode-0700 staging directory.
    enrollment_flags = {}
    items = {}
    summary_rows = []
    with tempfile.TemporaryDirectory(prefix='cs-studio-', dir=out_dir) as tmp:
        stage = Path(tmp)
        os.chmod(stage, 0o700)

        if ident:
            collector.write_secret(stage / 'identity.json', json.dumps(ident, indent=2) + '\n')
            items['identity'] = {'fields': sorted(ident.keys())}
            enrollment_flags['identity'] = True
            if unattended_single_disk:
                enrollment_flags['unattended_single_disk'] = True
            summary_rows.append(('identity', f'user={ident.get("username", "interactive")}, host={hostname or "auto"}'))

        if payload.get('generate_ssh_host_key', True):
            collector.generate_ed25519_keypair(stage / 'ssh_host_ed25519_key', f'root@{hostname or box_id}')
            items['ssh-host-key'] = {'algorithm': 'ed25519'}
            enrollment_flags['ssh_host_key'] = True
            summary_rows.append(('ssh-host-key', 'generated per-box ed25519'))

        ak_lines = [k.strip() for k in (payload.get('authorized_keys') or []) if isinstance(k, str) and k.strip()]
        if ak_lines:
            ak_text = enr.validate_authorized_keys('\n'.join(ak_lines))
            collector.write_secret(stage / 'authorized_keys', ak_text)
            items['authorized-keys'] = {'count': len(ak_text.splitlines())}
            enrollment_flags['ssh_authorized_keys'] = True
            summary_rows.append(('authorized-keys', f'{len(ak_text.splitlines())} public key(s)'))

        wifi_ssid = payload.get('wifi_ssid') or ''
        wifi_psk = payload.get('wifi_password') or ''
        if wifi_ssid:
            collector.write_secret(stage / 'wifi.nmconnection', enr.render_nm_wifi(wifi_ssid, wifi_psk))
            items['wifi'] = {'ssid': wifi_ssid}
            enrollment_flags['wifi'] = True
            summary_rows.append(('wifi', f'SSID={wifi_ssid}'))

        ts_key = (payload.get('tailscale_key') or '').strip()
        if ts_key:
            valid_ts = enr.validate_tailscale_key(ts_key)
            kind = 'oauth' if valid_ts.startswith('tskey-client-') else 'authkey'
            collector.write_secret(stage / 'authkey', valid_ts + '\n')
            meta = {'kind': kind}
            ts_tags = (payload.get('tailscale_tags') or '').strip()
            if ts_tags:
                clean_tags = enr.validate_tailscale_tags(ts_tags)
                collector.write_secret(stage / 'tailscale-tags', clean_tags + '\n')
                meta['tags'] = clean_tags
            items['tailscale'] = meta
            enrollment_flags['tailscale'] = kind
            summary_rows.append(('tailscale', kind + (f' ({meta.get("tags")})' if meta.get('tags') else '')))

        web_pass = payload.get('web_password') or ''
        if web_pass:
            web_user = username or 'swarm'
            ht = collector.hash_web_password(web_user, web_pass)
            collector.write_secret(stage / 'web.htpasswd', ht)
            items['web-access'] = {'kind': 'htpasswd'}
            enrollment_flags['web_access'] = True
            summary_rows.append(('web-access', f'hashed web.htpasswd for {web_user}'))

        claude_token = (payload.get('claude_token') or '').strip()
        if claude_token:
            ckind = payload.get('claude_kind', 'oauth')
            if ckind not in ('oauth', 'api'):
                raise ValueError('claude_kind must be oauth or api.')
            collector.write_secret(stage / 'claude-token', enr.validate_claude_token(claude_token) + '\n')
            items['claude'] = {'kind': ckind}
            enrollment_flags['claude'] = 'setup-token' if ckind == 'oauth' else 'api-key'
            summary_rows.append(('claude', 'setup-token' if ckind == 'oauth' else 'API key'))

        openai_key = (payload.get('openai_api_key') or '').strip()
        codex_auth_raw = (payload.get('codex_auth_json') or '').strip()
        if codex_auth_raw:
            json.loads(codex_auth_raw)
            collector.write_secret(stage / 'codex-auth.json', codex_auth_raw + '\n')
            items['codex-auth'] = {'kind': 'device-auth-mint'}
            enrollment_flags['codex'] = 'device-auth-mint'
            summary_rows.append(('codex-auth', 'throwaway device-auth mint'))
        elif openai_key:
            collector.write_secret(stage / 'openai-api-key', enr.validate_openai_key(openai_key) + '\n')
            items['codex-api'] = {'kind': 'api'}
            enrollment_flags['codex'] = 'api-key'
            summary_rows.append(('codex-api', 'OpenAI API key'))

        opencode_raw = (payload.get('opencode_auth_json') or '').strip()
        if opencode_raw:
            parsed = json.loads(opencode_raw)
            if not isinstance(parsed, dict):
                raise ValueError('OpenCode auth must be a JSON object.')
            collector.write_secret(stage / 'opencode-auth.json', opencode_raw + '\n')
            items['opencode'] = {'providers': sorted(parsed.keys())}
            enrollment_flags['opencode'] = True
            summary_rows.append(('opencode', f'{len(parsed)} provider(s)'))

        if payload.get('generate_github_key'):
            title = f'{hostname or box_id} {datetime.now(timezone.utc).strftime("%Y-%m-%d")}'
            pub = collector.generate_ed25519_keypair(stage / 'github-key', title)
            uploaded = False
            if payload.get('add_github_key'):
                collector.add_github_ssh_key(pub, title)
                uploaded = True
            items['github-ssh'] = {'key_title': title, 'uploaded': uploaded}
            enrollment_flags['github_ssh'] = True
            summary_rows.append(('github-ssh', f'per-box ed25519 ({title})' + (' [added via gh]' if uploaded else '')))

        github_pat = (payload.get('github_pat') or '').strip()
        if github_pat:
            collector.write_secret(stage / 'github-pat', enr.validate_github_pat(github_pat) + '\n')
            items['github-pat'] = {'kind': 'pat'}
            enrollment_flags['github_pat'] = True
            summary_rows.append(('github-pat', 'fine-grained PAT'))

        recipe_data = recipe_mod.validate({
            'schema': 1,
            'destination': destination,
            'tools': tools,
            'startup': startup,
            'agent_mode': agent_mode,
            'tuning': agent_mode,
            **({'enrollment': enrollment_flags} if enrollment_flags else {}),
        })
        recipe_path = out_dir / 'recipe.json'
        recipe_path.write_text(json.dumps(recipe_data, indent=2) + '\n', encoding='utf-8')
        os.chmod(recipe_path, 0o600)

        bundle_path = None
        revoke_md = ''
        if items:
            manifest = enr.validate_manifest({
                'version': enr.BUNDLE_VERSION,
                'box_id': box_id,
                'created_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
                'items': items,
            })
            collector.write_secret(stage / 'manifest.json', json.dumps(manifest, indent=2) + '\n')
            bundle_path = out_dir / 'code-swarm-enrollment.tar'
            enr.pack_bundle(stage, bundle_path)
            revoke_md = enr.render_revoke_md(manifest)
            revoke_path = out_dir / 'REVOKE.md'
            revoke_path.write_text(revoke_md, encoding='utf-8')
            os.chmod(revoke_path, 0o600)

    return {
        'ok': True,
        'box_id': box_id,
        'output_dir': str(out_dir),
        'recipe_path': str(recipe_path),
        'destination': destination,
        'bundle_path': str(bundle_path) if bundle_path else None,
        'revoke_md': revoke_md,
        'items': [{'name': k, 'source': v} for k, v in summary_rows],
    }


class JobRunner:
    def __init__(self):
        self.lock = threading.Lock()
        self.jobs = {}
        self.mints = {}

    def discard(self, jid):
        with self.lock:
            self.jobs.pop(jid, None)
            folder = self.mints.pop(jid, None)
        if folder:
            shutil.rmtree(folder, ignore_errors=True)

    def take_mint(self, jid):
        with self.lock:
            if not isinstance(jid, str) or jid not in self.mints or self.jobs[jid]['status'] != 'done':
                raise ValueError('Unknown, expired or incomplete device login.')
            folder = self.mints.pop(jid)
            self.jobs.pop(jid)
        try:
            profile = folder / 'codex'
            auth = profile / 'auth.json'
            if profile.is_symlink() or auth.is_symlink() or not auth.is_file() or auth.stat().st_size > enr.MAX_ITEM_BYTES:
                raise ValueError('Missing or invalid device login.')
            raw = auth.read_text(encoding='utf-8')
            json.loads(raw)
            return raw
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def close(self):
        for jid in list(self.jobs):
            self.discard(jid)

    def start(self, kind, cmd, stdin_text=None, mint=None):
        jid = 'job-' + secrets.token_hex(16)
        entry = {'id': jid, 'kind': kind, 'status': 'running', 'logs': [], 'returncode': None, 'started_at': time.time()}
        with self.lock:
            self.jobs[jid] = entry
            if mint:
                self.mints[jid] = mint

        def work():
            try:
                proc = subprocess.Popen(
                    cmd,
                    stdin=subprocess.PIPE if stdin_text is not None else subprocess.DEVNULL,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                    text=True,
                )
                if stdin_text is not None and proc.stdin is not None:
                    proc.stdin.write(stdin_text)
                    proc.stdin.close()
                assert proc.stdout is not None
                for line in proc.stdout:
                    with self.lock:
                        entry['logs'].append(line.rstrip('\n'))
                        if len(entry['logs']) > 400:
                            entry['logs'] = entry['logs'][-400:]
                rc = proc.wait()
                with self.lock:
                    entry['returncode'] = rc
                    entry['status'] = 'done' if rc == 0 else 'failed'
            except Exception as exc:
                with self.lock:
                    entry['logs'].append('Error: ' + str(exc))
                    entry['status'] = 'failed'
                    entry['returncode'] = 1
            finally:
                if mint and entry['status'] != 'done':
                    shutil.rmtree(mint, ignore_errors=True)
                    with self.lock:
                        self.mints.pop(jid, None)
                        entry['logs'] = ['Device login failed or expired.']
                timer = threading.Timer(300 if mint else 1800, self.discard, args=(jid,))
                timer.daemon = True
                timer.start()

        threading.Thread(target=work, daemon=True).start()
        return entry

    def get(self, jid):
        with self.lock:
            e = self.jobs.get(jid)
            return dict(e, logs=list(e['logs'])) if e else None


def make_handler(port, csrf_token, jobs):
    assets = {
        '/': ('text/html', (UI_DIR / 'index.html').read_bytes()),
        '/app.js': ('text/javascript', (UI_DIR / 'app.js').read_bytes()),
        '/style.css': ('text/css', (UI_DIR / 'style.css').read_bytes()),
        '/ui.css': ('text/css', (ROOT / 'brand' / 'ui.css').read_bytes()),
        '/lockup.svg': ('image/svg+xml', (ROOT / 'brand' / 'lockup.svg').read_bytes()),
        '/code-swarm-mark-dark.svg': ('image/svg+xml', (ROOT / 'brand' / 'code-swarm-mark-dark.svg').read_bytes()),
    }

    class Handler(http.server.BaseHTTPRequestHandler):
        timeout = 15

        def log_message(self, *_args):
            pass

        def _valid_host(self):
            return self.headers.get('Host', '') in (f'127.0.0.1:{port}', f'localhost:{port}')

        def _send(self, code, body, content_type='application/json'):
            data = body if isinstance(body, bytes) else json.dumps(body).encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', content_type + '; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.send_header('Cache-Control', 'no-store')
            self.send_header('X-Content-Type-Options', 'nosniff')
            self.send_header('X-Frame-Options', 'DENY')
            self.send_header('Content-Security-Policy', "default-src 'self'; frame-ancestors 'none'; base-uri 'none'; form-action 'self'")
            self.end_headers()
            self.wfile.write(data)

        def do_GET(self):
            if not self._valid_host():
                self.send_error(403); return
            path = self.path.split('?', 1)[0]
            if path == '/api/inspect':
                info = inspect_host()
                info['csrf_token'] = csrf_token
                self._send(200, info); return
            if path.startswith('/api/job/'):
                jid = path[len('/api/job/'):]
                job = jobs.get(jid)
                if not job:
                    self._send(404, {'error': 'Job not found'}); return
                self._send(200, job); return
            if path in assets:
                ctype, raw = assets[path]
                self._send(200, raw, ctype); return
            self.send_error(404)

        def do_POST(self):
            if not self._valid_host():
                self.send_error(403); return
            if self.headers.get('X-CodeSwarm-CSRF') != csrf_token:
                self._send(403, {'error': 'Invalid or missing CSRF token.'}); return
            try:
                length = int(self.headers.get('Content-Length', '0'))
                if not 0 <= length <= 262144:
                    raise ValueError('Payload too large.')
                body = json.loads(self.rfile.read(length).decode('utf-8') or '{}')
                if not isinstance(body, dict):
                    raise ValueError('Expected an object.')
            except (ValueError, UnicodeDecodeError) as exc:
                self._send(400, {'error': str(exc)}); return

            path = self.path.split('?', 1)[0]
            try:
                if path == '/api/build-bundle':
                    result = build_bundle_from_payload(body)
                    self._send(200, result); return
                if path in ('/api/job/build-clean', '/api/job/personalize'):
                    recipe_path = check_job_destination(body)
                    if platform.system() != 'Darwin':
                        raise ValueError('Use a Mac with Lima and QEMU for ISO builds.')
                if path == '/api/job/build-clean':
                    out_dir = Path(body.get('output_dir') or (DEFAULT_OUT_BASE / ('clean-' + time.strftime('%Y%m%d-%H%M%S'))))
                    job = jobs.start('build-clean', [sys.executable, str(ROOT / 'builder/mac.py'), 'build', '--recipe', str(recipe_path), '--output', str(out_dir)])
                    self._send(200, {'ok': True, 'job_id': job['id'], 'output_dir': str(out_dir)}); return
                if path == '/api/job/personalize':
                    bundle_path = Path(body.get('bundle_path', ''))
                    if (bundle_path != recipe_path.with_name('code-swarm-enrollment.tar')
                            or bundle_path.is_symlink() or not bundle_path.is_file()):
                        raise ValueError('Use the enrollment bundle assembled with this recipe.')
                    if body.get('confirm') != 'PRIVATE':
                        raise ValueError('Type PRIVATE to confirm private ISO remastering.')
                    out_dir = Path(body.get('output_dir') or (bundle_path.parent / ('iso-' + time.strftime('%H%M%S'))))
                    job = jobs.start('personalize', [sys.executable, str(ROOT / 'builder/mac.py'), 'personalize', '--bundle', str(bundle_path), '--output', str(out_dir)], stdin_text='PRIVATE\n')
                    self._send(200, {'ok': True, 'job_id': job['id'], 'output_dir': str(out_dir)}); return
                if path == '/api/job/mint-codex':
                    if not shutil.which('codex'):
                        raise ValueError('codex CLI is not installed on this machine.')
                    tmp_dir = Path(tempfile.mkdtemp(prefix='cs-codex-mint-'))
                    os.chmod(tmp_dir, 0o700)
                    cmd = [sys.executable, '-c', (
                        'import os, pathlib, subprocess, sys; '
                        f'd = pathlib.Path({str(tmp_dir)!r}); '
                        'c = d / "codex"; c.mkdir(mode=0o700, exist_ok=True); '
                        'env = dict(os.environ, HOME=str(d), CODEX_HOME=str(c)); '
                        'rc = subprocess.run(["codex", "login", "--device-auth"], env=env, timeout=900).returncode; '
                        'sys.exit(rc)'
                    )]
                    job = jobs.start('mint-codex', cmd, mint=tmp_dir)
                    self._send(200, {'ok': True, 'job_id': job['id']}); return
                if path == '/api/mint-codex/read':
                    raw = jobs.take_mint(body.get('job_id', ''))
                    self._send(200, {'ok': True, 'codex_auth_json': raw}); return
                self.send_error(404)
            except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
                self._send(400, {'error': str(exc)})

    return Handler


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--port', type=int, default=8767)
    p.add_argument('--no-browser', action='store_true')
    args = p.parse_args()
    token = secrets.token_urlsafe(24)
    jobs = JobRunner()
    server = http.server.ThreadingHTTPServer(('127.0.0.1', args.port), make_handler(args.port, token, jobs))
    url = f'http://127.0.0.1:{args.port}/'
    print(f'CodeSwarm Studio Onboarding: {url}', flush=True)
    if not args.no_browser:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        jobs.close()


if __name__ == '__main__':
    main()

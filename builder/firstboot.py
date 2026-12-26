#!/usr/bin/python3 -I
"""Installed-only, bounded enrollment (Bundle v2 manifest + legacy v1 authkey).

Never runs on the live medium, never resets existing Tailscale state, claims each
item atomically before acting, installs secrets at mode 0600, and deletes every
consumed bundle secret immediately.
"""
import fcntl
import json
import os
from pathlib import Path
import pwd
import secrets
import shutil
import urllib.parse
import tempfile
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    import codeswarm_enrollment as enr
except ImportError:
    import enrollment as enr


def eligible(root):
    return (root / 'var/lib/code-swarm/admin-provisioned').is_file() and not (
        (root / 'run/live/medium').exists() or
        'boot=live' in (root / 'proc/cmdline').read_text().split()
    )


def run(args, timeout=15):
    return subprocess.run(args, timeout=timeout, stdin=subprocess.DEVNULL,
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL).returncode


def secure_key(folder, key):
    return not (folder.is_symlink() or key.is_symlink() or folder.stat().st_uid or key.stat().st_uid or
                folder.stat().st_mode & 0o077 or key.stat().st_mode & 0o077)


def secure_dir(folder):
    return folder.is_dir() and not folder.is_symlink() and folder.stat().st_uid == 0 and not (folder.stat().st_mode & 0o077)


def _fsync_write(path, text, mode=0o600):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(text)
            f.flush()
            os.fchmod(f.fileno(), mode)
            os.fsync(f.fileno())
        os.replace(tmp, path)
        directory = os.open(path.parent, os.O_RDONLY | os.O_DIRECTORY)
        try:
            os.fsync(directory)
        finally:
            os.close(directory)
    finally:
        Path(tmp).unlink(missing_ok=True)


def _claim(state_path):
    """Persist an atomic 'attempting' claim before acting; returns False if already claimed."""
    state_path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    try:
        with state_path.open('x', encoding='utf-8') as f:
            f.write('attempting\n')
            f.flush()
            os.fsync(f.fileno())
    except FileExistsError:
        return False
    os.chmod(state_path, 0o600)
    directory = os.open(state_path.parent, os.O_RDONLY | os.O_DIRECTORY)
    try:
        os.fsync(directory)
    finally:
        os.close(directory)
    return True


def _resolve_owner(root, folder):
    for candidate in (root / 'etc/code-swarm/owner', root / 'etc/codex-remote/owner'):
        if candidate.is_file():
            name = candidate.read_text(encoding='utf-8').strip()
            if name:
                return name
    ident = folder / 'identity.json'
    if ident.is_file():
        try:
            name = json.loads(ident.read_text(encoding='utf-8')).get('username')
            if name:
                return name
        except (OSError, ValueError):
            pass
    try:
        for entry in pwd.getpwall():
            if 1000 <= entry.pw_uid < 60000 and entry.pw_shell not in ('/usr/sbin/nologin', '/bin/false'):
                return entry.pw_name
    except OSError:
        pass
    return None


def _owner_info(root, owner_name):
    if not owner_name:
        return None
    if root == Path('/'):
        entry = pwd.getpwnam(owner_name)
        return entry.pw_uid, entry.pw_gid, Path(entry.pw_dir)
    # Synthetic root (unit tests): place home under root/home/<owner>.
    home = root / 'home' / owner_name
    home.mkdir(parents=True, exist_ok=True)
    return None, None, home


def _install_owner_file(target, data, uid, gid, mode=0o600):
    # Never follow owner-controlled links with root privileges. Create every
    # missing directory as the owner, even with the firstboot unit's 0077 umask.
    if uid is not None:
        account = pwd.getpwuid(uid)
        target.relative_to(account.pw_dir)
        pid = os.fork()
        if pid:
            if os.waitpid(pid, 0)[1]:
                raise OSError('Owner file installation failed.')
            return
        try:
            os.initgroups(account.pw_name, gid)
            os.setgid(gid)
            os.setuid(uid)
            _install_owner_file(target, data, None, None, mode)
        except BaseException:
            os._exit(1)
        os._exit(0)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    _fsync_write(target, data.decode('utf-8') if isinstance(data, bytes) else data, mode)


def _record_history(root, event):
    history = root / 'var/lib/code-swarm/history.jsonl'
    try:
        history.parent.mkdir(parents=True, exist_ok=True)
        with history.open('a', encoding='utf-8') as stream:
            stream.write(json.dumps(event, separators=(',', ':')) + '\n')
            stream.flush()
            os.fsync(stream.fileno())
    except OSError:
        pass


def _mint_t3_pair_handback(root, owner_name):
    """After Tailscale is Running, mint a 5-minute pairing hand-back file (never logged)."""
    if root != Path('/') or not owner_name or not shutil.which('t3'):
        return
    try:
        account = pwd.getpwnam(owner_name)
        result = subprocess.run(
            ['runuser', '-u', owner_name, '--', 'env', f'XDG_RUNTIME_DIR=/run/user/{account.pw_uid}',
             '/bin/sh', '-c', 'systemctl --user start code-swarm-t3.service && t3 pair --tailscale --tailscale-serve-port 8443'],
            capture_output=True, text=True, timeout=25, stdin=subprocess.DEVNULL,
        )
        if result.returncode:
            return False
        for token in (result.stdout or '').split():
            url = urllib.parse.urlsplit(token)
            if url.scheme == 'https' and (url.hostname or '').endswith('.ts.net') and url.port == 8443 and not url.username:
                now = time.time()
                payload = json.dumps({'url': token, 'created_at': now, 'expires_at': now + 300})
                path = root / 'run/code-swarm-t3-pair.json'
                if run(['systemd-run', '--quiet', '--on-active=300s', '/usr/bin/rm', '-f', str(path)], 10):
                    return False
                _fsync_write(path, payload, mode=0o600)
                os.chown(path, account.pw_uid, account.pw_gid)
                return True
    except (KeyError, ValueError, OSError, subprocess.SubprocessError):
        pass
    return False


def _apply_tailscale(root, folder, meta):
    key = folder / 'authkey'
    tags_file = folder / 'tailscale-tags'
    if not key.is_file() or not secure_key(folder, key):
        return 'invalid-key'
    if (root / 'var/lib/tailscale/tailscaled.state').exists():
        key.unlink(missing_ok=True)
        tags_file.unlink(missing_ok=True)
        return 'skipped-existing-identity'
    outcome = 'failed-owner-review-required'
    try:
        if run(['systemctl', 'enable', '--now', 'tailscaled'], 30):
            return outcome
        cmd = ['tailscale', 'up', '--auth-key=file:' + str(key), '--timeout=240s']
        if tags_file.is_file() and secure_key(folder, tags_file):
            tags = enr.validate_tailscale_tags(tags_file.read_text(encoding='utf-8'))
            cmd.append('--advertise-tags=' + tags)
        run(cmd, 260)
        result = subprocess.run(['tailscale', 'status', '--json'], timeout=10,
                                capture_output=True, stdin=subprocess.DEVNULL)
        status = json.loads(result.stdout)
        if status.get('BackendState') == 'Running':
            outcome = 'connected'
        elif status.get('BackendState') == 'NeedsMachineAuth':
            outcome = 'pending-device-approval'
    except (subprocess.SubprocessError, ValueError, OSError):
        pass
    finally:
        key.unlink(missing_ok=True)
        tags_file.unlink(missing_ok=True)
    return outcome


def _apply_web_access(root, folder, owner_name):
    src = folder / 'web.htpasswd'
    if not src.is_file() or not secure_key(folder, src):
        return 'invalid'
    try:
        ht = enr.validate_web_htpasswd(src.read_text(encoding='utf-8'))
        cfg_dir = root / 'etc/codex-remote'
        cfg_dir.mkdir(mode=0o755, parents=True, exist_ok=True)
        os.chmod(cfg_dir, 0o755)
        www_gid = 0
        if root == Path('/'):
            try:
                www_gid = pwd.getpwnam('www-data').pw_gid
                os.chown(cfg_dir, 0, www_gid)
            except KeyError:
                pass
        _fsync_write(cfg_dir / 'web.htpasswd', ht, mode=0o640)
        if root == Path('/') and www_gid:
            os.chown(cfg_dir / 'web.htpasswd', 0, www_gid)
        vnc_pw = secrets.token_urlsafe(12)[:8]
        _fsync_write(cfg_dir / 'desktop-credentials.json', json.dumps({'password': vnc_pw}), mode=0o640)
        if root == Path('/') and www_gid:
            os.chown(cfg_dir / 'desktop-credentials.json', 0, www_gid)
        if root == Path('/'):
            encoded = subprocess.run(['/usr/bin/tigervncpasswd', '-f'], input=(vnc_pw + '\n').encode(),
                                     capture_output=True, check=True, timeout=10).stdout
            fd = os.open(cfg_dir / 'greeter.passwd', os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
            with os.fdopen(fd, 'wb') as out:
                out.write(encoded)
                out.flush()
                os.fsync(out.fileno())
            os.chmod(cfg_dir / 'greeter.passwd', 0o600)
        if owner_name:
            _fsync_write(cfg_dir / 'owner', owner_name + '\n', mode=0o644)
        _fsync_write(cfg_dir / 'access-model', 'greeter\n', mode=0o644)
        _fsync_write(cfg_dir / 'automatic', '1\n', mode=0o644)
        _fsync_write(cfg_dir / 'enabled', '1\n', mode=0o644)
        if root == Path('/'):
            site = Path('/etc/nginx/sites-enabled/codex-remote')
            if not site.exists() and not site.is_symlink() and Path('/etc/nginx/sites-available/code-swarm-desktop').exists():
                site.symlink_to('/etc/nginx/sites-available/code-swarm-desktop')
            if (run(['/usr/sbin/nginx', '-t'], 10)
                    or run(['/usr/bin/systemctl', 'reload-or-restart', 'nginx.service'], 20)
                    or run(['/usr/bin/systemctl', 'enable', '--now', 'code-swarm-remote.timer'], 20)
                    or run(['/usr/local/libexec/code-swarm-remote-helper', 'reconcile'], 60)):
                return 'failed'
            remote = json.loads(Path('/run/code-swarm-remote.json').read_text())
            if remote.get('state') != 'on':
                return 'pending-remote-access'
        return 'installed'
    finally:
        src.unlink(missing_ok=True)


def _apply_item(root, folder, name, meta, owner_tuple, owner_name=None):
    uid, gid, home = owner_tuple if owner_tuple else (None, None, None)
    if name == 'wifi':
        src = folder / 'wifi.nmconnection'
        if not src.is_file() or not secure_key(folder, src):
            return 'invalid'
        try:
            content = enr.validate_nm_wifi(src.read_text(encoding='utf-8'))
            target = root / 'etc/NetworkManager/system-connections/codeswarm-wifi.nmconnection'
            _fsync_write(target, content, mode=0o600)
            if root == Path('/') and run(['nmcli', 'connection', 'reload'], 15):
                return 'reload-failed'
            return 'installed'
        finally:
            src.unlink(missing_ok=True)

    if name == 'tailscale':
        return _apply_tailscale(root, folder, meta)

    if name == 'web-access':
        return _apply_web_access(root, folder, owner_name)

    if home is None:
        return 'missing-owner'

    if name == 'claude':
        src = folder / 'claude-token'
        if not src.is_file() or not secure_key(folder, src):
            return 'invalid'
        try:
            token = enr.validate_claude_token(src.read_text(encoding='utf-8'))
            settings_path = home / '.claude/settings.json'
            existing = {}
            if settings_path.is_file():
                try:
                    existing = json.loads(settings_path.read_text(encoding='utf-8'))
                except (OSError, ValueError):
                    existing = {}
            if not isinstance(existing, dict):
                existing = {}
            env_map = existing.get('env') if isinstance(existing.get('env'), dict) else {}
            env_key = 'ANTHROPIC_API_KEY' if meta.get('kind') == 'api' else 'CLAUDE_CODE_OAUTH_TOKEN'
            env_map[env_key] = token
            existing['env'] = env_map
            _install_owner_file(settings_path, json.dumps(existing, indent=2) + '\n', uid, gid, 0o600)
            return 'installed'
        finally:
            src.unlink(missing_ok=True)

    if name == 'codex-api':
        src = folder / 'openai-api-key'
        if not src.is_file() or not secure_key(folder, src):
            return 'invalid'
        try:
            key = enr.validate_openai_key(src.read_text(encoding='utf-8'))
            _install_owner_file(home / '.codex/auth.json', json.dumps({'OPENAI_API_KEY': key}, indent=2) + '\n', uid, gid, 0o600)
            return 'installed'
        finally:
            src.unlink(missing_ok=True)

    if name == 'codex-auth':
        src = folder / 'codex-auth.json'
        if not src.is_file() or not secure_key(folder, src):
            return 'invalid'
        try:
            raw = src.read_text(encoding='utf-8')
            json.loads(raw)
            _install_owner_file(home / '.codex/auth.json', raw, uid, gid, 0o600)
            return 'installed'
        finally:
            src.unlink(missing_ok=True)

    if name == 'opencode':
        src = folder / 'opencode-auth.json'
        if not src.is_file() or not secure_key(folder, src):
            return 'invalid'
        try:
            raw = src.read_text(encoding='utf-8')
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError('Invalid OpenCode auth JSON')
            _install_owner_file(home / '.local/share/opencode/auth.json', raw, uid, gid, 0o600)
            return 'installed'
        finally:
            src.unlink(missing_ok=True)

    if name == 'github-ssh':
        priv = folder / 'github-key'
        pub = folder / 'github-key.pub'
        if not priv.is_file() or not pub.is_file() or not secure_key(folder, priv):
            return 'invalid'
        try:
            priv_text = enr.validate_ssh_private_key(priv.read_text(encoding='utf-8'))
            pub_text = enr.validate_authorized_keys(pub.read_text(encoding='utf-8'))
            ssh_dir = home / '.ssh'
            _install_owner_file(ssh_dir / 'id_ed25519_github', priv_text, uid, gid, 0o600)
            _install_owner_file(ssh_dir / 'id_ed25519_github.pub', pub_text, uid, gid, 0o644)
            cfg_path = ssh_dir / 'config'
            existing = cfg_path.read_text(encoding='utf-8') if cfg_path.is_file() else ''
            block = (
                '\n# CodeSwarm GitHub identity\n'
                'Host github.com\n'
                '  IdentityFile ~/.ssh/id_ed25519_github\n'
                '  IdentitiesOnly yes\n'
            )
            if 'id_ed25519_github' not in existing:
                _install_owner_file(cfg_path, existing + block, uid, gid, 0o600)
            return 'installed'
        finally:
            priv.unlink(missing_ok=True)
            pub.unlink(missing_ok=True)

    if name == 'github-pat':
        src = folder / 'github-pat'
        if not src.is_file() or not secure_key(folder, src):
            return 'invalid'
        try:
            pat = enr.validate_github_pat(src.read_text(encoding='utf-8'))
            hosts_yml = f'github.com:\n    oauth_token: {pat}\n    git_protocol: ssh\n'
            _install_owner_file(home / '.config/gh/hosts.yml', hosts_yml, uid, gid, 0o600)
            return 'installed'
        finally:
            src.unlink(missing_ok=True)

    return 'skipped'


def _run_legacy_v1(root, folder):
    """Preserve exact v1 single-authkey semantics for existing workflows and tests."""
    key = folder / 'authkey'
    state = root / 'var/lib/code-swarm/enrollment-status'
    if not key.is_file():
        return 0
    if not secure_key(folder, key):
        return 1
    if state.exists() or (root / 'var/lib/tailscale/tailscaled.state').exists():
        key.unlink()
        return 1
    if not _claim(state):
        key.unlink(missing_ok=True)
        return 1
    outcome = 'failed-owner-review-required'
    try:
        if run(['systemctl', 'enable', '--now', 'tailscaled'], 30):
            return 1
        run(['tailscale', 'up', '--auth-key=file:' + str(key), '--timeout=240s'], 260)
        result = subprocess.run(['tailscale', 'status', '--json'], timeout=10,
                                capture_output=True, stdin=subprocess.DEVNULL)
        status = json.loads(result.stdout)
        if status.get('BackendState') == 'Running':
            outcome = 'connected'
        elif status.get('BackendState') == 'NeedsMachineAuth':
            outcome = 'pending-device-approval'
    except (subprocess.SubprocessError, ValueError, OSError):
        pass
    finally:
        key.unlink(missing_ok=True)
        state.write_text(outcome + '\n')
        state.chmod(0o600)
    return 0 if outcome == 'connected' else 1


def _run_bundle_v2(root, folder):
    manifest_path = folder / 'manifest.json'
    if not secure_dir(folder) or not secure_key(folder, manifest_path):
        return 1
    try:
        manifest = enr.validate_manifest(json.loads(manifest_path.read_text(encoding='utf-8')))
    except (OSError, ValueError):
        return 1

    owner_name = _resolve_owner(root, folder)
    owner_tuple = _owner_info(root, owner_name)
    state_dir = root / 'var/lib/code-swarm/enrollment'
    state_dir.mkdir(mode=0o700, parents=True, exist_ok=True)

    # Persist only non-secret intent before deleting the installer identity.
    intent = state_dir / 'policy.json'
    ident_data = {}
    if 'identity' in manifest['items']:
        identity_file = folder / 'identity.json'
        try:
            if identity_file.is_file() and secure_key(folder, identity_file):
                identity = enr.validate_identity(json.loads(identity_file.read_text()))
                ident_data = {k: identity.get(k, False) for k in ('agent_mode', 'passwordless_sudo')}
                ident_data['box_id'] = manifest['box_id']
                _fsync_write(intent, json.dumps(ident_data))
            elif not identity_file.exists() and intent.is_file():
                ident_data = json.loads(intent.read_text())
            if ident_data.get('box_id') != manifest['box_id']:
                ident_data = {'invalid': True}
        except (OSError, ValueError):
            ident_data = {'invalid': True}

    results = {}
    # Installer-phase items are recorded as already consumed if listed.
    for installer_item in ('identity', 'ssh-host-key', 'authorized-keys'):
        if installer_item in manifest['items']:
            results[installer_item] = 'installer-applied'
            for fname in enr.ITEMS[installer_item]['files']:
                (folder / fname).unlink(missing_ok=True)

    if ident_data.get('invalid'):
        results['identity'] = 'invalid'
    for name in enr.FIRSTBOOT_ORDER:
        if name not in manifest['items']:
            continue
        item_state = state_dir / f'{name}.status'
        if not _claim(item_state):
            existing = item_state.read_text(encoding='utf-8').strip() if item_state.is_file() else 'already-claimed'
            results[name] = 'interrupted-reenroll' if existing in ('', 'attempting') else existing
            for fname in (*enr.ITEMS[name]['files'], *enr.ITEMS[name].get('optional_files', ())):
                (folder / fname).unlink(missing_ok=True)
            continue
        try:
            outcome = _apply_item(root, folder, name, manifest['items'][name], owner_tuple, owner_name=owner_name)
        except (OSError, ValueError, subprocess.SubprocessError):
            outcome = 'failed'
        finally:
            for fname in (*enr.ITEMS[name]['files'], *enr.ITEMS[name].get('optional_files', ())):
                (folder / fname).unlink(missing_ok=True)
        _fsync_write(item_state, outcome + '\n')
        results[name] = outcome
    if ident_data.get('agent_mode') or ident_data.get('passwordless_sudo'):
        agent = ident_data.get('agent_mode') is True
        name = 'agent-mode' if agent else 'passwordless-sudo'
        results[name] = 'failed'
        if root == Path('/') and owner_name:
            try:
                uid = pwd.getpwnam(owner_name).pw_uid
                if 1000 <= uid < 60000:
                    subprocess.run(['/usr/local/libexec/code-swarm-agent-mode-helper',
                                    'enable' if agent else 'grant-sudo'],
                                   env=dict(os.environ, SUDO_UID=str(uid)), check=True,
                                   stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                   stderr=subprocess.DEVNULL, timeout=120)
                    results[name] = 'enabled'
            except (KeyError, OSError, subprocess.SubprocessError):
                pass

    if results.get('tailscale') == 'connected':
        if _mint_t3_pair_handback(root, owner_name) is False:
            results['t3-pair'] = 'pair-manually'
    any_failed = any(value not in ('installed', 'connected', 'installer-applied', 'enabled')
                     for value in results.values())
    summary = {
        'version': manifest['version'],
        'box_id': manifest['box_id'],
        'completed_at': time.time(),
        'items': results,
        'overall': 'partial' if any_failed else 'complete',
    }
    _fsync_write(root / 'var/lib/code-swarm/enrollment-status.json', json.dumps(summary, indent=2) + '\n', mode=0o644)
    _fsync_write(root / 'var/lib/code-swarm/enrollment-status', ('partial' if any_failed else results.get('tailscale', 'complete')) + '\n', mode=0o600)
    _record_history(root, {'ts': time.time(), 'event': 'firstboot-enrollment', 'box_id': manifest['box_id'], 'overall': summary['overall'], 'items': results})
    manifest_path.unlink(missing_ok=True)
    intent.unlink(missing_ok=True)
    return 1 if any_failed else 0


def main(root=Path('/')):
    if os.geteuid() != 0 or not eligible(root):
        return 1
    folder = root / 'etc/code-swarm-enrollment'
    if (folder / 'manifest.json').is_file():
        return _run_bundle_v2(root, folder)
    return _run_legacy_v1(root, folder)


if __name__ == '__main__':
    if os.geteuid() != 0:
        raise SystemExit(1)
    with open('/run/code-swarm-firstboot.lock', 'w') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        raise SystemExit(main())

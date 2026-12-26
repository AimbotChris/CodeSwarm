#!/usr/bin/env python3
"""Build-time credential collector for Enrollment Bundle v2.

Secrets travel only by file path or hidden interactive prompt (never argv,
env, chat, or logs). Prints a source-only summary table and REVOKE.md.
"""
import argparse
from datetime import datetime, timezone
import getpass
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enrollment as enr


def write_secret(path, content):
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    with os.fdopen(fd, 'wb') as stream:
        data = content if isinstance(content, bytes) else content.encode('utf-8')
        stream.write(data)
        stream.flush()
        os.fsync(stream.fileno())
    os.chmod(path, 0o600)


def read_secret_file(path):
    p = Path(path)
    if p.is_symlink() or not p.is_file():
        raise ValueError('Secret input must be a regular file, not a symlink: ' + str(p))
    if p.stat().st_size > enr.MAX_ITEM_BYTES:
        raise ValueError('Secret file exceeds size limit: ' + str(p))
    return p.read_text(encoding='utf-8')


def generate_ed25519_keypair(private_path, comment):
    if private_path.exists():
        private_path.unlink()
    pub_path = private_path.with_name(private_path.name + '.pub')
    if pub_path.exists():
        pub_path.unlink()
    subprocess.run(
        ['ssh-keygen', '-q', '-t', 'ed25519', '-N', '', '-C', comment, '-f', str(private_path)],
        check=True, stdin=subprocess.DEVNULL,
    )
    os.chmod(private_path, 0o600)
    os.chmod(pub_path, 0o600)
    return pub_path


def mint_codex_device_auth():
    """Mint a dedicated Codex auth.json in a throwaway profile (never touches host profile)."""
    if not shutil.which('codex'):
        raise RuntimeError('codex CLI is not installed on this machine.')
    with tempfile.TemporaryDirectory(prefix='codeswarm-codex-mint-') as tmp:
        os.chmod(tmp, 0o700)
        codex_home = Path(tmp) / 'codex'
        codex_home.mkdir(mode=0o700)
        env = dict(os.environ, HOME=tmp, CODEX_HOME=str(codex_home))
        subprocess.run(['codex', 'login', '--device-auth'], check=True, env=env)
        auth_file = codex_home / 'auth.json'
        if not auth_file.is_file():
            raise RuntimeError('Codex device login did not produce auth.json.')
        raw = auth_file.read_text(encoding='utf-8')
        json.loads(raw)
        return raw


def add_github_ssh_key(pub_path, title):
    if not shutil.which('gh'):
        raise RuntimeError('gh CLI is not installed on this machine.')
    subprocess.run(['gh', 'ssh-key', 'add', str(pub_path), '--title', title], check=True)


def hash_web_password(username, password):
    if not isinstance(password, str) or len(password) < 12 or len(password.encode()) > 72 or any(c in password for c in '\r\n\x00'):
        raise ValueError('Web password must be 12–72 UTF-8 bytes without line breaks.')
    if shutil.which('htpasswd'):
        out = subprocess.run(['htpasswd', '-niB', username], input=password + '\n',
                             capture_output=True, text=True, check=True).stdout
        return enr.validate_web_htpasswd(out)
    return enr.validate_web_htpasswd(f'{username}:{enr.sha512_crypt(password)}')


def collect(args):
    stage = Path(args.stage)
    if stage.exists():
        raise ValueError('Staging directory already exists; pass a fresh path: ' + str(stage))
    box_id = args.box_id or enr.new_box_id()
    created_at = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    items = {}
    sources = []

    ident = enr.validate_identity(json.loads(read_secret_file(args.identity_file))) if args.identity_file else {}
    if args.unattended_single_disk:
        ident['unattended_single_disk'] = True
    if args.agent_mode:
        ident['agent_mode'] = True
    if args.passwordless_sudo or ident.get('agent_mode'):
        ident['passwordless_sudo'] = True

    if args.plan:
        for key in ('unattended_single_disk', 'agent_mode', 'passwordless_sudo'):
            print(f'{key} = {ident.get(key, False)}')
        print(f'Enrollment Bundle v2 Plan (box_id={box_id})')
        plan_rows = [
            ('identity', args.identity_file or ('interactive' if args.interactive else None)),
            ('ssh-host-key', 'generated ed25519 keypair' if args.generate_ssh_host_key else None),
            ('authorized-keys', args.authorized_keys_file),
            ('wifi', f'SSID={args.wifi_ssid}' if args.wifi_ssid else None),
            ('tailscale', args.tailscale_key_file or ('prompt' if args.interactive else None)),
            ('web-access', args.web_htpasswd_file or args.web_pass_file or ('prompt' if args.prompt_web_password else None)),
            ('claude', args.claude_token_file),
            ('codex-api', args.openai_key_file),
            ('codex-auth', 'throwaway device-auth mint' if args.mint_codex_auth else args.codex_auth_file),
            ('opencode', args.opencode_auth_file),
            ('github-ssh', 'generated ed25519 keypair' + (' + gh ssh-key add' if args.add_github_key else '') if args.generate_github_key else None),
            ('github-pat', args.github_pat_file),
        ]
        for name, src in plan_rows:
            if src:
                print(f'  - {name:16s} <- {src}')
        return None

    os.umask(0o077)
    stage.mkdir(mode=0o700, parents=True)
    try:
        hostname = box_id
        owner_user = None
        if ident.get('unattended_single_disk') and not args.confirm_single_disk_erase:
            if not sys.stdin.isatty() or input('Type SINGLE-DISK-ERASE to enable unattended single-internal-disk install: ') != 'SINGLE-DISK-ERASE':
                raise ValueError('Cancelled unattended single-disk install.')
        if ident:
            ident = enr.validate_identity(ident)
            hostname = ident.get('hostname') or ident.get('hostname_prefix') or box_id
            owner_user = ident.get('username')
            write_secret(stage / 'identity.json', json.dumps(ident, indent=2) + '\n')
            items['identity'] = {'fields': sorted(ident.keys())}
            sources.append(('identity', args.identity_file or 'cli flags'))

        if args.generate_ssh_host_key:
            generate_ed25519_keypair(stage / 'ssh_host_ed25519_key', f'root@{hostname}')
            items['ssh-host-key'] = {'algorithm': 'ed25519'}
            sources.append(('ssh-host-key', 'generated per-box ed25519'))

        if args.authorized_keys_file:
            ak = enr.validate_authorized_keys(read_secret_file(args.authorized_keys_file))
            write_secret(stage / 'authorized_keys', ak)
            items['authorized-keys'] = {'count': len(ak.splitlines())}
            sources.append(('authorized-keys', args.authorized_keys_file))

        if args.wifi_ssid:
            if args.wifi_pass_file:
                psk = read_secret_file(args.wifi_pass_file).strip()
                src = args.wifi_pass_file
            elif args.interactive and sys.stdin.isatty():
                psk = getpass.getpass(f'Wi-Fi passphrase for {args.wifi_ssid} (hidden): ')
                src = 'hidden prompt'
            else:
                raise ValueError('Provide --wifi-pass-file or --interactive for Wi-Fi.')
            write_secret(stage / 'wifi.nmconnection', enr.render_nm_wifi(args.wifi_ssid, psk))
            psk = None
            items['wifi'] = {'ssid': args.wifi_ssid}
            sources.append(('wifi', src))

        if args.tailscale_key_file or (args.interactive and sys.stdin.isatty() and args.prompt_tailscale):
            if args.tailscale_key_file:
                key = enr.validate_tailscale_key(read_secret_file(args.tailscale_key_file))
                src = args.tailscale_key_file
            else:
                key = enr.validate_tailscale_key(getpass.getpass('Tailscale auth key or OAuth secret (hidden): '))
                src = 'hidden prompt'
            kind = 'oauth' if key.startswith('tskey-client-') else 'authkey'
            write_secret(stage / 'authkey', key + '\n')
            key = None
            meta = {'kind': kind}
            if args.tailscale_tags:
                tags = enr.validate_tailscale_tags(args.tailscale_tags)
                write_secret(stage / 'tailscale-tags', tags + '\n')
                meta['tags'] = tags
            items['tailscale'] = meta
            sources.append(('tailscale', src))

        if args.web_htpasswd_file or args.web_pass_file or (args.prompt_web_password and sys.stdin.isatty()):
            if args.web_htpasswd_file:
                ht = enr.validate_web_htpasswd(read_secret_file(args.web_htpasswd_file))
                src = args.web_htpasswd_file
            else:
                web_user = args.web_user or owner_user
                if not web_user:
                    raise ValueError('Provide --web-user or identity.json username when hashing a web password.')
                if args.web_pass_file:
                    raw_pw = read_secret_file(args.web_pass_file).strip()
                    src = args.web_pass_file
                else:
                    raw_pw = getpass.getpass(f'Settings/Desktop web password for {web_user} (12-72 bytes, hidden): ')
                    src = 'hidden prompt'
                ht = hash_web_password(web_user, raw_pw)
                raw_pw = None
            write_secret(stage / 'web.htpasswd', ht)
            items['web-access'] = {'kind': 'htpasswd'}
            sources.append(('web-access', src))

        if args.claude_token_file:
            token = enr.validate_claude_token(read_secret_file(args.claude_token_file))
            write_secret(stage / 'claude-token', token + '\n')
            token = None
            items['claude'] = {'kind': args.claude_kind}
            sources.append(('claude', args.claude_token_file))

        if args.openai_key_file:
            key = enr.validate_openai_key(read_secret_file(args.openai_key_file))
            write_secret(stage / 'openai-api-key', key + '\n')
            key = None
            items['codex-api'] = {'kind': 'api'}
            sources.append(('codex-api', args.openai_key_file))

        if args.mint_codex_auth or args.codex_auth_file:
            raw = mint_codex_device_auth() if args.mint_codex_auth else read_secret_file(args.codex_auth_file)
            json.loads(raw)
            write_secret(stage / 'codex-auth.json', raw)
            raw = None
            items['codex-auth'] = {'kind': 'device-auth-mint'}
            sources.append(('codex-auth', 'throwaway device-auth mint' if args.mint_codex_auth else args.codex_auth_file))

        if args.opencode_auth_file:
            raw = read_secret_file(args.opencode_auth_file)
            parsed = json.loads(raw)
            if not isinstance(parsed, dict):
                raise ValueError('opencode-auth.json must be a JSON object.')
            write_secret(stage / 'opencode-auth.json', raw)
            raw = None
            items['opencode'] = {'providers': sorted(parsed.keys())}
            sources.append(('opencode', args.opencode_auth_file))

        if args.generate_github_key:
            title = f'{hostname} {datetime.now(timezone.utc).strftime("%Y-%m-%d")}'
            pub = generate_ed25519_keypair(stage / 'github-key', title)
            if args.add_github_key:
                add_github_ssh_key(pub, title)
            items['github-ssh'] = {'key_title': title, 'uploaded': bool(args.add_github_key)}
            sources.append(('github-ssh', 'generated ed25519' + (' (added via gh)' if args.add_github_key else '')))

        if args.github_pat_file:
            pat = enr.validate_github_pat(read_secret_file(args.github_pat_file))
            write_secret(stage / 'github-pat', pat + '\n')
            pat = None
            items['github-pat'] = {'kind': 'pat'}
            sources.append(('github-pat', args.github_pat_file))

        manifest = enr.validate_manifest({'version': enr.BUNDLE_VERSION, 'box_id': box_id,
                                            'created_at': created_at, 'items': items})
        write_secret(stage / 'manifest.json', json.dumps(manifest, indent=2) + '\n')

        if args.bundle_out:
            enr.pack_bundle(stage, Path(args.bundle_out))
            revoke_path = Path(args.bundle_out).with_name('REVOKE.md')
            try:
                write_secret(revoke_path, enr.render_revoke_md(manifest))
            except BaseException:
                Path(args.bundle_out).unlink(missing_ok=True)
                raise

        print(f'Collected Bundle v2 (box_id={box_id}):')
        for name, src in sources:
            print(f'  - {name:16s} <- {src}')
        return manifest
    except BaseException:
        shutil.rmtree(stage, ignore_errors=True)
        raise


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--stage', required=True, help='Fresh mode-0700 staging directory')
    p.add_argument('--bundle-out', help='Optional path to write packed bundle .tar (+ REVOKE.md)')
    p.add_argument('--box-id')
    p.add_argument('--plan', action='store_true', help='Show collection plan without writing secrets')
    p.add_argument('--interactive', action='store_true')
    p.add_argument('--prompt-tailscale', action='store_true')
    p.add_argument('--identity-file')
    p.add_argument('--agent-mode', action='store_true', help='Enable unattended Agent Mode (includes passwordless sudo) on first boot')
    p.add_argument('--passwordless-sudo', action='store_true', help='Enable passwordless sudo for owner account on first boot')
    p.add_argument('--unattended-single-disk', action='store_true', help='Opt in to unattended install when exactly 1 non-USB internal disk exists')
    p.add_argument('--confirm-single-disk-erase', action='store_true', help='Non-interactive confirmation for --unattended-single-disk')
    p.add_argument('--web-htpasswd-file', help='Pre-hashed web.htpasswd file for first-boot Settings & Private Desktop')
    p.add_argument('--web-pass-file', help='Mode-0600 file containing plaintext web password to hash into web.htpasswd')
    p.add_argument('--web-user', help='Web username if not supplied in identity.json')
    p.add_argument('--prompt-web-password', action='store_true')
    p.add_argument('--generate-ssh-host-key', action='store_true')
    p.add_argument('--authorized-keys-file')
    p.add_argument('--wifi-ssid')
    p.add_argument('--wifi-pass-file')
    p.add_argument('--tailscale-key-file')
    p.add_argument('--tailscale-tags')
    p.add_argument('--claude-token-file')
    p.add_argument('--claude-kind', choices=['oauth', 'api'], default='oauth')
    p.add_argument('--openai-key-file')
    p.add_argument('--codex-auth-file')
    p.add_argument('--mint-codex-auth', action='store_true')
    p.add_argument('--opencode-auth-file')
    p.add_argument('--generate-github-key', action='store_true')
    p.add_argument('--add-github-key', action='store_true')
    p.add_argument('--github-pat-file')
    args = p.parse_args()
    collect(args)


if __name__ == '__main__':
    try:
        main()
    except (ValueError, RuntimeError, OSError, subprocess.SubprocessError) as error:
        print('Collection failed: ' + str(error), file=sys.stderr)
        raise SystemExit(1)

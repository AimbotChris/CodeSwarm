#!/usr/bin/env python3
"""Enrollment Bundle v2 schema, validators, safe archive helpers, and REVOKE.md generator.

Secrets are transported only inside root-owned 0700 directories / 0600 files or
stdin streams. No credential values ever appear in manifests, logs, or REVOKE.md.
"""
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import secrets
import tarfile

BUNDLE_VERSION = 2
MAX_ITEM_BYTES = 65536
MAX_BUNDLE_BYTES = 512 * 1024

# Closed registry of allowed enrollment items and their metadata.
ITEMS = {
    'identity': {
        'files': ('identity.json',),
        'phase': 'installer',
        'policy': 'installer-consume',
        'revoke': 'Local OS password/account — change with `passwd` on the box.',
    },
    'ssh-host-key': {
        'files': ('ssh_host_ed25519_key', 'ssh_host_ed25519_key.pub'),
        'phase': 'installer',
        'policy': 'install-to',
        'target': '/etc/ssh/ssh_host_ed25519_key',
        'mode': 0o600,
        'revoke': 'Per-box SSH host key — rotate the existing Ed25519 keypair on the box, reload SSH and verify the new fingerprint before updating known_hosts.',
    },
    'authorized-keys': {
        'files': ('authorized_keys',),
        'phase': 'installer',
        'policy': 'install-to',
        'target': '~/.ssh/authorized_keys',
        'mode': 0o600,
        'revoke': 'Public SSH keys only — remove unwanted lines from ~/.ssh/authorized_keys on the box.',
    },
    'wifi': {
        'files': ('wifi.nmconnection',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '/etc/NetworkManager/system-connections/codeswarm-wifi.nmconnection',
        'mode': 0o600,
        'revoke': 'Wi-Fi PSK — rotate your Wi-Fi password or delete /etc/NetworkManager/system-connections/codeswarm-wifi.nmconnection.',
    },
    'tailscale': {
        'files': ('authkey',),
        'optional_files': ('tailscale-tags',),
        'phase': 'firstboot',
        'policy': 'delete-after-use',
        'revoke': 'Tailscale admin console -> Settings -> Keys (revoke auth key / OAuth client) and Machines (remove device).',
    },
    'web-access': {
        'files': ('web.htpasswd',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '/etc/codex-remote/web.htpasswd',
        'mode': 0o640,
        'revoke': 'Change desktop/settings web password in Private Desktop Setup or delete /etc/codex-remote/web.htpasswd.',
    },
    'claude': {
        'files': ('claude-token',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '~/.claude/settings.json',
        'mode': 0o600,
        'revoke': 'Anthropic Console / Claude Account Settings -> revoke setup-token session or API key.',
    },
    'codex-api': {
        'files': ('openai-api-key',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '~/.codex/auth.json',
        'mode': 0o600,
        'revoke': 'OpenAI Platform -> API Keys -> revoke the per-box key.',
    },
    'codex-auth': {
        'files': ('codex-auth.json',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '~/.codex/auth.json',
        'mode': 0o600,
        'experimental': True,
        'revoke': 'ChatGPT Settings -> Security -> Log out all / revoke Codex device session.',
    },
    'opencode': {
        'files': ('opencode-auth.json',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '~/.local/share/opencode/auth.json',
        'mode': 0o600,
        'revoke': 'Revoke each provider API key included in OpenCode auth in its provider dashboard.',
    },
    'github-ssh': {
        'files': ('github-key', 'github-key.pub'),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '~/.ssh/id_ed25519_github',
        'mode': 0o600,
        'revoke': 'GitHub -> Settings -> SSH and GPG keys -> delete the key titled for this box.',
    },
    'github-pat': {
        'files': ('github-pat',),
        'phase': 'firstboot',
        'policy': 'install-to',
        'target': '~/.config/gh/hosts.yml',
        'mode': 0o600,
        'revoke': 'GitHub -> Settings -> Developer settings -> Personal access tokens -> revoke the per-box PAT.',
    },
}

FIRSTBOOT_ORDER = (
    'wifi',
    'tailscale',
    'web-access',
    'claude',
    'codex-api',
    'codex-auth',
    'opencode',
    'github-ssh',
    'github-pat',
)

ALL_ALLOWED_FILES = {'manifest.json'}
for _spec in ITEMS.values():
    ALL_ALLOWED_FILES.update(_spec['files'])
    ALL_ALLOWED_FILES.update(_spec.get('optional_files', ()))


_B64_CRYPT = './0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz'


def sha512_crypt(password, salt=None, rounds=5000):
    """Pure-stdlib Ulrich Drepper SHA-512 crypt ($6$...) compatible with Debian/glibc & nginx."""
    pw = password.encode('utf-8')
    if salt is None:
        salt = ''.join(secrets.choice(_B64_CRYPT) for _ in range(16))
    salt_bytes = salt[:16].encode('ascii')

    def _repeat(digest, length):
        q, r = divmod(length, len(digest))
        return digest * q + digest[:r]

    # Step 4-8: Digest B
    b = hashlib.sha512(pw + salt_bytes + pw).digest()
    # Step 1-12: Digest A
    a_ctx = hashlib.sha512(pw + salt_bytes)
    a_ctx.update(_repeat(b, len(pw)))
    n = len(pw)
    while n > 0:
        a_ctx.update(b if (n & 1) else pw)
        n >>= 1
    dp_a = a_ctx.digest()

    # Step 13-16: Digest DP -> P
    dp_ctx = hashlib.sha512()
    for _ in range(len(pw)):
        dp_ctx.update(pw)
    p_bytes = _repeat(dp_ctx.digest(), len(pw))

    # Step 17-20: Digest DS -> S
    ds_ctx = hashlib.sha512()
    for _ in range(16 + dp_a[0]):
        ds_ctx.update(salt_bytes)
    s_bytes = _repeat(ds_ctx.digest(), len(salt_bytes))

    # Step 21: 5000 rounds
    c = dp_a
    for i in range(rounds):
        ctx = hashlib.sha512()
        ctx.update(p_bytes if (i & 1) else c)
        if i % 3:
            ctx.update(s_bytes)
        if i % 7:
            ctx.update(p_bytes)
        ctx.update(c if (i & 1) else p_bytes)
        c = ctx.digest()

    # Step 22: Base64 encoding in Drepper's SHA-512 byte permutation order
    order = (
        (0, 21, 42), (22, 43, 1), (44, 2, 23), (3, 24, 45), (25, 46, 4),
        (47, 5, 26), (6, 27, 48), (28, 49, 7), (50, 8, 29), (9, 30, 51),
        (31, 52, 10), (53, 11, 32), (12, 33, 54), (34, 55, 13), (56, 14, 35),
        (15, 36, 57), (37, 58, 16), (59, 17, 38), (18, 39, 60), (40, 61, 19),
        (62, 20, 41),
    )
    out = []
    for i2, i1, i0 in order:
        w = (c[i2] << 16) | (c[i1] << 8) | c[i0]
        for _ in range(4):
            out.append(_B64_CRYPT[w & 0x3F])
            w >>= 6
    w = c[63]
    for _ in range(2):
        out.append(_B64_CRYPT[w & 0x3F])
        w >>= 6

    prefix = f'$6$rounds={rounds}${salt[:16]}$' if rounds != 5000 else f'$6${salt[:16]}$'
    return prefix + ''.join(out)


def new_box_id():
    return 'cs-' + secrets.token_hex(6)


def validate_tailscale_key(value):
    text = value.strip()
    if re.fullmatch(r'tskey-(?:auth|client)-[A-Za-z0-9_-]{16,256}', text):
        return text
    raise ValueError('Expected a Tailscale auth key (tskey-auth-...) or OAuth client secret (tskey-client-...).')


def validate_tailscale_tags(value):
    tags = [t.strip() for t in value.strip().split(',') if t.strip()]
    if not tags or any(not re.fullmatch(r'tag:[a-zA-Z0-9][a-zA-Z0-9_-]{0,62}', t) for t in tags):
        raise ValueError('Tailscale tags must be comma-separated tag:<name> entries.')
    return ','.join(tags)


def validate_identity(data):
    if not isinstance(data, dict):
        raise ValueError('identity.json must be a JSON object.')
    allowed = {'username', 'password_hash', 'hostname', 'hostname_prefix', 'timezone',
               'git_name', 'git_email', 'computer_name', 'agent_mode',
               'passwordless_sudo', 'unattended_single_disk', 'security_updates'}
    extra = set(data) - allowed
    if extra:
        raise ValueError('Unexpected identity fields: ' + ', '.join(sorted(extra)))
    cleaned = {}
    if 'username' in data:
        u = data['username']
        if not isinstance(u, str) or not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', u) or u == 'root':
            raise ValueError('Invalid Linux username.')
        cleaned['username'] = u
    if 'password_hash' in data:
        ph = data['password_hash']
        if not isinstance(ph, str) or not re.fullmatch(r'\$(?:6|y|5)\$[A-Za-z0-9./$+=_-]{20,256}', ph):
            raise ValueError('password_hash must be a crypt(3) SHA-512 ($6$) or yescrypt ($y$) hash.')
        cleaned['password_hash'] = ph
    for key in ('hostname', 'hostname_prefix'):
        if key in data:
            h = data[key]
            if not isinstance(h, str) or not re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,40}[a-z0-9])?', h):
                raise ValueError('Invalid ' + key + '.')
            cleaned[key] = h
    if 'hostname' in cleaned and 'hostname_prefix' in cleaned:
        raise ValueError('Specify either hostname or hostname_prefix, not both.')
    if 'timezone' in data:
        tz = data['timezone']
        if not isinstance(tz, str) or not re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){0,2}', tz):
            raise ValueError('Invalid timezone.')
        cleaned['timezone'] = tz
    if 'git_name' in data:
        gn = data['git_name']
        if not isinstance(gn, str) or not 1 <= len(gn.strip()) <= 80 or any(c in gn for c in '\r\n\x00'):
            raise ValueError('Invalid git_name.')
        cleaned['git_name'] = gn.strip()
    if 'git_email' in data:
        ge = data['git_email']
        if not isinstance(ge, str) or not re.fullmatch(r'[^@\s\r\n\x00]{1,64}@[^@\s\r\n\x00]{1,190}', ge):
            raise ValueError('Invalid git_email.')
        cleaned['git_email'] = ge
    if 'computer_name' in data:
        cn = data['computer_name'].strip() if isinstance(data['computer_name'], str) else ''
        if not 1 <= len(cn) <= 48 or not all(c.isalnum() or c in " ._()-'" for c in cn) or not any(c.isalnum() for c in cn):
            raise ValueError('Invalid computer_name.')
        cleaned['computer_name'] = cn
    for flag in ('agent_mode', 'passwordless_sudo', 'unattended_single_disk', 'security_updates'):
        if flag in data:
            if type(data[flag]) is not bool:
                raise ValueError(flag + ' must be a boolean.')
            cleaned[flag] = data[flag]
    return cleaned


def validate_web_htpasswd(text):
    line = text.strip()
    if not line or '\n' in line or '\r' in line or '\x00' in line or ':' not in line:
        raise ValueError('web.htpasswd must contain a single username:hash entry.')
    user, hashed = line.split(':', 1)
    if not re.fullmatch(r'[a-z_][a-z0-9_-]{0,31}', user):
        raise ValueError('Invalid web.htpasswd username.')
    if not re.fullmatch(r'(?:\$2[aby]\$|\$6\$|\$apr1\$|\{SHA\})[A-Za-z0-9./$+=_-]{16,256}', hashed):
        raise ValueError('web.htpasswd must store a hashed password (bcrypt, SHA-512, or apr1), never plaintext.')
    return f'{user}:{hashed}\n'


def validate_authorized_keys(text):
    lines = [line.strip() for line in text.splitlines() if line.strip() and not line.strip().startswith('#')]
    if not lines or len(lines) > 64:
        raise ValueError('authorized_keys must contain 1–64 public keys.')
    for line in lines:
        if any(c in line for c in '\r\n\x00'):
            raise ValueError('Invalid line in authorized_keys.')
        parts = line.split()
        if len(parts) < 2 or parts[0] not in (
            'ssh-ed25519', 'ssh-rsa', 'ecdsa-sha2-nistp256', 'ecdsa-sha2-nistp384',
            'ecdsa-sha2-nistp521', 'sk-ssh-ed25519@openssh.com', 'sk-ecdsa-sha2-nistp256@openssh.com'
        ):
            raise ValueError('Only standard OpenSSH public key lines are accepted.')
    return '\n'.join(lines) + '\n'


_OPENSSH_BEGIN = '-----BEGIN ' + 'OPENSSH PRIVATE KEY-----'
_OPENSSH_END = '-----END ' + 'OPENSSH PRIVATE KEY-----'


def validate_ssh_private_key(text):
    if _OPENSSH_BEGIN not in text or _OPENSSH_END not in text:
        raise ValueError('Expected an OpenSSH private key.')
    if len(text.encode()) > MAX_ITEM_BYTES:
        raise ValueError('SSH private key is too large.')
    return text


def validate_claude_token(text):
    token = text.strip()
    if not token or len(token) > 4096 or any(c in token for c in '\r\n\x00 \t'):
        raise ValueError('Invalid Claude token format.')
    if not (token.startswith('sk-ant-') or len(token) >= 24):
        raise ValueError('Claude token looks too short.')
    return token


def validate_openai_key(text):
    key = text.strip()
    if not key or len(key) > 512 or any(c in key for c in '\r\n\x00 \t') or not key.startswith('sk-'):
        raise ValueError('Expected an OpenAI API key beginning with sk-.')
    return key


def validate_github_pat(text):
    pat = text.strip()
    if not re.fullmatch(r'(?:github_pat_[A-Za-z0-9_]{20,256}|ghp_[A-Za-z0-9]{20,256})', pat):
        raise ValueError('Expected a GitHub fine-grained or classic personal access token.')
    return pat


def render_nm_wifi(ssid, psk):
    """Render a NetworkManager keyfile for WPA-PSK Wi-Fi (installed at 0600 root:root)."""
    if not isinstance(ssid, str) or not 1 <= len(ssid.encode('utf-8')) <= 32 or any(c in ssid for c in '\r\n\x00'):
        raise ValueError('Wi-Fi SSID must be 1–32 UTF-8 bytes without control characters.')
    if not isinstance(psk, str) or not 8 <= len(psk) <= 63 or any(c in psk for c in '\r\n\x00'):
        raise ValueError('Wi-Fi passphrase must be 8–63 characters without line breaks.')
    digest = hashlib.sha256(('codeswarm-wifi:' + ssid).encode()).hexdigest()
    # NetworkManager accepts byte arrays for arbitrary SSIDs and GLib
    # keyfile escapes for strings. Preserve literal backslashes and spaces.
    ssid = ''.join(f'{byte};' for byte in ssid.encode('utf-8'))
    psk = psk.replace('\\', '\\\\').replace(' ', '\\s').replace('\t', '\\t')
    # Preserve the original SSID-derived UUID across encoding changes.
    uuid = f'{digest[:8]}-{digest[8:12]}-4{digest[13:16]}-8{digest[17:20]}-{digest[20:32]}'
    return (
        '[connection]\n'
        'id=CodeSwarm Wi-Fi\n'
        f'uuid={uuid}\n'
        'type=wifi\n'
        'autoconnect=true\n'
        '\n'
        '[wifi]\n'
        'mode=infrastructure\n'
        f'ssid={ssid}\n'
        '\n'
        '[wifi-security]\n'
        'key-mgmt=wpa-psk\n'
        f'psk={psk}\n'
        '\n'
        '[ipv4]\n'
        'method=auto\n'
        '\n'
        '[ipv6]\n'
        'method=auto\n'
    )


def validate_nm_wifi(text):
    if '[connection]' not in text or '[wifi]' not in text or 'ssid=' not in text:
        raise ValueError('Invalid NetworkManager Wi-Fi connection file.')
    if len(text.encode()) > 8192 or '\x00' in text:
        raise ValueError('Wi-Fi connection file is oversized or contains NUL bytes.')
    return text


def validate_manifest(manifest):
    if not isinstance(manifest, dict):
        raise ValueError('Bundle manifest must be a JSON object.')
    if manifest.get('version') != BUNDLE_VERSION:
        raise ValueError(f'Unsupported enrollment bundle version: {manifest.get("version")}')
    box_id = manifest.get('box_id', '')
    if not isinstance(box_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{4,64}', box_id):
        raise ValueError('Invalid manifest box_id.')
    if 'created_at' in manifest and not re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ', str(manifest['created_at'])):
        raise ValueError('Invalid manifest timestamp.')
    items = manifest.get('items')
    if not isinstance(items, dict) or not items:
        raise ValueError('Bundle manifest must declare at least one item.')
    for name, meta in items.items():
        if name not in ITEMS:
            raise ValueError('Unknown enrollment item: ' + str(name))
        if not isinstance(meta, dict):
            raise ValueError('Invalid metadata for item: ' + name)
        if name == 'claude' and meta.get('kind', 'oauth') not in ('oauth', 'api'):
            raise ValueError('Claude token kind must be oauth or api.')
        if name == 'tailscale' and meta.get('kind', 'authkey') not in ('authkey', 'oauth'):
            raise ValueError('Tailscale credential kind must be authkey or oauth.')
    return manifest


def render_revoke_md(manifest):
    """Generate a human-readable revocation guide without any secret values."""
    validate_manifest(manifest)
    lines = [
        '# CodeSwarm Private ISO — Credential Revocation Guide',
        '',
        f'- Box ID: `{manifest["box_id"]}`',
        f'- Generated: `{manifest.get("created_at", datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"))}`',
        '- Security reminder: this private ISO and any USB stick flashed from it contain live credentials.',
        '  Never upload, sync, or commit them. Filesystem deletion is not secure erasure.',
        '',
        '## Baked items and how to revoke each one',
        '',
    ]
    for name, meta in manifest['items'].items():
        spec = ITEMS[name]
        extra = []
        # Only validated enums are safe to copy into the owner guide.
        if name in ('claude', 'tailscale') and meta.get('kind'):
            extra.append(f'kind={meta["kind"]}')
        if spec.get('experimental'):
            extra.append('experimental')
        suffix = f' ({", ".join(extra)})' if extra else ''
        lines.append(f'- **{name}**{suffix}: {spec["revoke"]}')
    lines.append('')
    return '\n'.join(lines)


def pack_bundle(source_dir, destination):
    """Pack a validated bundle directory into a root-owned 0600 tar archive."""
    source_dir = Path(source_dir)
    manifest = validate_manifest(json.loads((source_dir / 'manifest.json').read_text(encoding='utf-8')))
    expected = {'manifest.json'}
    for name in manifest['items']:
        spec = ITEMS[name]
        for fname in spec['files']:
            if not (source_dir / fname).is_file():
                raise ValueError(f'Missing bundle file for {name}: {fname}')
            expected.add(fname)
        for fname in spec.get('optional_files', ()):
            if (source_dir / fname).is_file():
                expected.add(fname)
    actual = {p.name for p in source_dir.iterdir()}
    unexpected = actual - expected
    if unexpected:
        raise ValueError('Unexpected files in bundle directory: ' + ', '.join(sorted(unexpected)))
    total = 0
    fd = os.open(destination, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
    try:
        with os.fdopen(fd, 'wb') as stream, tarfile.open(fileobj=stream, mode='w') as tar:
            for fname in sorted(expected):
                path = source_dir / fname
                if path.is_symlink() or not path.is_file():
                    raise ValueError('Bundle members must be regular files: ' + fname)
                data = path.read_bytes()
                if fname == 'identity.json':
                    identity = validate_identity(json.loads(data))
                    data = (json.dumps(identity, indent=2) + '\n').encode('utf-8')
                if len(data) > MAX_ITEM_BYTES:
                    raise ValueError('Bundle member exceeds size limit: ' + fname)
                total += len(data)
                if total > MAX_BUNDLE_BYTES:
                    raise ValueError('Bundle exceeds total size limit.')
                info = tarfile.TarInfo(fname)
                info.size = len(data)
                info.mode = 0o600
                info.uid = info.gid = 0
                info.uname = info.gname = 'root'
                tar.addfile(info, io.BytesIO(data))
    except BaseException:
        Path(destination).unlink(missing_ok=True)
        raise
    return manifest


def extract_bundle(archive_path, destination_dir):
    """Safely extract a Bundle v2 archive into a 0700 directory; fail closed on any anomaly."""
    archive_path = Path(archive_path)
    destination_dir = Path(destination_dir)
    if archive_path.is_symlink() or not archive_path.is_file():
        raise ValueError('Bundle archive must be a regular file.')
    if archive_path.stat().st_size > MAX_BUNDLE_BYTES + 65536:
        raise ValueError('Bundle archive exceeds maximum allowed size.')
    destination_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chmod(destination_dir, 0o700)
    extracted = {}
    with tarfile.open(archive_path, 'r:*') as tar:
        members = tar.getmembers()
        if len(members) > 32:
            raise ValueError('Too many members in enrollment bundle.')
        for member in members:
            rel = Path(member.name)
            if (rel.is_absolute() or '..' in rel.parts or len(rel.parts) != 1
                    or member.name not in ALL_ALLOWED_FILES or not member.isfile()):
                raise ValueError('Unsafe or unexpected bundle member: ' + member.name)
            if member.name in extracted or member.size > MAX_ITEM_BYTES:
                raise ValueError('Oversized bundle member: ' + member.name)
            stream = tar.extractfile(member)
            if stream is None:
                raise ValueError('Unreadable bundle member: ' + member.name)
            data = stream.read(MAX_ITEM_BYTES + 1)
            if len(data) > MAX_ITEM_BYTES:
                raise ValueError('Oversized bundle member: ' + member.name)
            extracted[member.name] = data
    if 'manifest.json' not in extracted:
        raise ValueError('Bundle archive is missing manifest.json.')
    manifest = validate_manifest(json.loads(extracted['manifest.json'].decode('utf-8')))
    for name, data in extracted.items():
        target = destination_dir / name
        fd = os.open(target, os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, 'O_NOFOLLOW', 0), 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(data)
            out.flush()
            os.fsync(out.fileno())
        os.chmod(target, 0o600)
    return manifest

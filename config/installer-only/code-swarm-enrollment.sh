#!/bin/sh
# Installer-only: copy and apply ISO-root Enrollment Bundle v2 into /target.
# Does nothing on plain public ISOs (when /cdrom/code-swarm-enrollment.tar is absent).
set -eu
BUNDLE=/cdrom/code-swarm-enrollment.tar
[ -f "$BUNDLE" ] || exit 0
owner=${1:?owner username required}
[ -d /target/etc ]
[ -x /target/usr/bin/python3 ]

# Stage bundle safely into /target/etc/code-swarm-enrollment (root:root, 0700).
[ ! -L "$BUNDLE" ] && [ "$(wc -c < "$BUNDLE")" -le 580000 ] || exit 1
umask 077
stage=$(mktemp -d /target/.codeswarm.XXXXXX)
trap 'rm -f "$stage/bundle.tar"; rmdir "$stage"' EXIT
cp "$BUNDLE" "$stage/bundle.tar"
chroot /target /usr/bin/python3 -I - "${stage#/target}/bundle.tar" "$owner" <<'PY'
import json, os, pathlib, re, sys, tarfile
sys.path.insert(0, '/usr/local/libexec')
import codeswarm_enrollment as enrollment

bundle = pathlib.Path(sys.argv[1])
owner = sys.argv[2]
target = pathlib.Path('/')
dest = target / 'etc/code-swarm-enrollment'
MAX_ITEM = 65536
ALLOWED = {
    'manifest.json', 'identity.json', 'ssh_host_ed25519_key', 'ssh_host_ed25519_key.pub',
    'authorized_keys', 'wifi.nmconnection', 'authkey', 'tailscale-tags', 'web.htpasswd', 'claude-token',
    'openai-api-key', 'codex-auth.json', 'opencode-auth.json', 'github-key', 'github-key.pub', 'github-pat',
}

if bundle.is_symlink() or not bundle.is_file() or bundle.stat().st_size > 580000:
    raise SystemExit('Invalid enrollment bundle archive.')
dest.mkdir(mode=0o700, parents=True, exist_ok=True)
os.chmod(dest, 0o700)

extracted = {}
with tarfile.open(bundle, 'r:*') as tar:
    members = tar.getmembers()
    if len(members) > 32:
        raise SystemExit('Too many members in enrollment bundle.')
    for m in members:
        p = pathlib.Path(m.name)
        if p.is_absolute() or '..' in p.parts or len(p.parts) != 1 or m.name not in ALLOWED or not m.isfile():
            raise SystemExit('Unsafe enrollment bundle member: ' + m.name)
        if m.name in extracted or m.size > MAX_ITEM:
            raise SystemExit('Oversized enrollment bundle member: ' + m.name)
        data = tar.extractfile(m).read(MAX_ITEM + 1)
        if len(data) > MAX_ITEM:
            raise SystemExit('Oversized enrollment bundle member: ' + m.name)
        extracted[m.name] = data

if 'manifest.json' not in extracted:
    raise SystemExit('Enrollment bundle missing manifest.json.')
manifest = json.loads(extracted['manifest.json'].decode('utf-8'))
enrollment.validate_manifest(manifest)
required = {'manifest.json'}
optional = set()
for item in manifest['items']:
    required.update(enrollment.ITEMS[item]['files'])
    optional.update(enrollment.ITEMS[item].get('optional_files', ()))
if not required <= extracted.keys() <= required | optional:
    raise SystemExit('Bundle contents do not match the manifest.')
if 'identity.json' in extracted:
    enrollment.validate_identity(json.loads(extracted['identity.json']))

for name, data in extracted.items():
    out = dest / name
    fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, 'wb') as f:
        f.write(data)
    os.chmod(out, 0o600)

# Remove the temporary transport copy before configuring the owner.
bundle.unlink()
# Record installed owner for firstboot v2.
cs_etc = target / 'etc/code-swarm'
cs_etc.mkdir(mode=0o755, parents=True, exist_ok=True)
os.chmod(cs_etc, 0o755)
(cs_etc / 'owner').write_text(owner + '\n', encoding='utf-8')
os.chmod(cs_etc / 'owner', 0o644)

# Apply identity items inside /target.
if 'identity.json' in extracted:
    ident = json.loads(extracted['identity.json'].decode('utf-8'))
    hostname = ident.get('hostname')
    if not hostname and ident.get('hostname_prefix'):
        suffix = (target / 'etc/hostname').read_text().strip().split('-')[-1][:6]
        hostname = f"{ident['hostname_prefix']}-{suffix}"
    if hostname and re.fullmatch(r'[a-z0-9](?:[a-z0-9-]{0,40}[a-z0-9])?', hostname):
        (target / 'etc/hostname').write_text(hostname + '\n', encoding='utf-8')
        hosts = target / 'etc/hosts'
        if hosts.is_file():
            lines = [l for l in hosts.read_text().splitlines() if not re.match(r'^\s*127\.0\.1\.1\s', l)]
            lines.append(f'127.0.1.1\t{hostname}')
            hosts.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    if ident.get('computer_name'):
        (cs_etc / 'computer-name').write_text(ident['computer_name'].strip() + '\n', encoding='utf-8')
        os.chmod(cs_etc / 'computer-name', 0o644)
    if ident.get('timezone') and re.fullmatch(r'[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+){0,2}', ident['timezone']):
        tz_target = pathlib.Path('/usr/share/zoneinfo') / ident['timezone']
        if (target / str(tz_target).lstrip('/')).exists():
            (target / 'etc/timezone').write_text(ident['timezone'] + '\n', encoding='utf-8')
            lt = target / 'etc/localtime'
            lt.unlink(missing_ok=True)
            lt.symlink_to(tz_target)

# Install per-box SSH host keypair if present.
if 'ssh_host_ed25519_key' in extracted and 'ssh_host_ed25519_key.pub' in extracted:
    ssh_etc = target / 'etc/ssh'
    ssh_etc.mkdir(mode=0o755, parents=True, exist_ok=True)
    for fname, mode in (('ssh_host_ed25519_key', 0o600), ('ssh_host_ed25519_key.pub', 0o644)):
        out = ssh_etc / fname
        fd = os.open(out, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, mode)
        with os.fdopen(fd, 'wb') as f:
            f.write(extracted[fname])
        os.chmod(out, mode)
PY

# Install owner authorized_keys and git identity inside /target chroot.
chroot /target /usr/bin/python3 -I - "$owner" <<'PY'
import json, os, pathlib, pwd, sys
owner = sys.argv[1]
entry = pwd.getpwnam(owner)
home = pathlib.Path(entry.pw_dir)
bundle = pathlib.Path('/etc/code-swarm-enrollment')

ak = bundle / 'authorized_keys'
if ak.is_file():
    ssh_dir = home / '.ssh'
    ssh_dir.mkdir(mode=0o700, parents=True, exist_ok=True)
    os.chown(ssh_dir, entry.pw_uid, entry.pw_gid)
    target = ssh_dir / 'authorized_keys'
    target.write_bytes(ak.read_bytes())
    os.chmod(target, 0o600)
    os.chown(target, entry.pw_uid, entry.pw_gid)
    ak.unlink()

ident_file = bundle / 'identity.json'
if ident_file.is_file():
    ident = json.loads(ident_file.read_text(encoding='utf-8'))
    if ident.get('git_name') or ident.get('git_email'):
        gitconfig = home / '.gitconfig'
        lines = ['[user]']
        if ident.get('git_name'):
            lines.append(f"\tname = {ident['git_name']}")
        if ident.get('git_email'):
            lines.append(f"\temail = {ident['git_email']}")
        gitconfig.write_text('\n'.join(lines) + '\n', encoding='utf-8')
        os.chmod(gitconfig, 0o644)
        os.chown(gitconfig, entry.pw_uid, entry.pw_gid)
PY
echo 'Code Swarm: enrollment bundle staged for first boot'

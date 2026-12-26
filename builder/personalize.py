#!/usr/bin/python3 -I
"""Fast ISO-root private remaster (Bundle v2 + v1 authkey compat).

Maps /code-swarm-enrollment.tar directly onto the clean ISO root via xorriso
without unsquashing/resquashing the filesystem, then emits SHA256SUMS + REVOKE.md.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

BASE = Path('/work/output/code-swarm-amd64.iso')
WORK = Path('/var/lib/code-swarm-private')
MARKER = Path('/etc/code-swarm-builder')
FIRSTBOOT = Path('/work/builder/firstboot.py')

sys.path.insert(0, str(Path(__file__).resolve().parent))
import enrollment as enr


def digest(path, algorithm='sha256'):
    h = hashlib.new(algorithm)
    with path.open('rb') as f:
        for block in iter(lambda: f.read(4 * 1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def run(args):
    subprocess.run(args, check=True, stdin=subprocess.DEVNULL,
                   stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def patch_checksums(text, changes, algorithm):
    lines = []
    seen = set()
    for line in text.splitlines():
        parts = line.split(None, 1)
        if len(parts) != 2:
            raise RuntimeError('Invalid checksum manifest')
        name = parts[1].lstrip('*')
        name = name[2:] if name.startswith('./') else name
        if name in changes:
            line = digest(changes[name], algorithm) + '  ./' + name
            seen.add(name)
        lines.append(line)
    for name in sorted(set(changes) - seen):
        lines.append(digest(changes[name], algorithm) + '  ./' + name)
    return '\n'.join(lines) + '\n'


def build_bundle_from_stdin(work_dir, bundle_stdin=False):
    """Build a verified Bundle v2 tar from either a raw Bundle v2 tar or a single Tailscale key."""
    bundle_dir = work_dir / 'bundle'
    bundle_dir.mkdir(mode=0o700)
    bundle_tar = work_dir / 'code-swarm-enrollment.tar'
    if bundle_stdin:
        raw = sys.stdin.buffer.read(enr.MAX_BUNDLE_BYTES + 65537)
        if not raw or len(raw) > enr.MAX_BUNDLE_BYTES + 65536:
            raise ValueError('Bundle archive from stdin is empty or oversized.')
        incoming = work_dir / 'incoming.tar'
        fd = os.open(incoming, os.O_WRONLY | os.O_CREAT | os.O_TRUNC | os.O_NOFOLLOW, 0o600)
        with os.fdopen(fd, 'wb') as out:
            out.write(raw)
        raw = None
        enr.extract_bundle(incoming, bundle_dir)
        incoming.unlink()
        manifest = enr.pack_bundle(bundle_dir, bundle_tar)
        return bundle_tar, manifest

    # Legacy v1 compatibility: single Tailscale key on stdin wrapped into Bundle v2.
    raw_key = sys.stdin.buffer.read(512).strip()
    key = enr.validate_tailscale_key(raw_key.decode('ascii'))
    raw_key = None
    kind = 'oauth' if key.startswith('tskey-client-') else 'authkey'
    manifest = {
        'version': enr.BUNDLE_VERSION,
        'box_id': enr.new_box_id(),
        'created_at': datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
        'items': {'tailscale': {'kind': kind}},
    }
    (bundle_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    (bundle_dir / 'authkey').write_text(key + '\n', encoding='utf-8')
    key = None
    os.chmod(bundle_dir / 'authkey', 0o600)
    os.chmod(bundle_dir / 'manifest.json', 0o600)
    enr.pack_bundle(bundle_dir, bundle_tar)
    return bundle_tar, manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle-stdin', action='store_true',
                        help='Read a pre-collected Bundle v2 tar archive on stdin instead of a single Tailscale key')
    args = parser.parse_args()

    assert os.geteuid() == 0
    assert MARKER.read_text().strip() == 'codeswarm-builder-v1'
    assert not WORK.exists() and not WORK.is_symlink(), 'Private work already exists; owner review required'
    assert digest(BASE) == (BASE.parent / 'SHA256SUMS').read_text().split()[0]
    os.umask(0o077)
    WORK.mkdir(mode=0o700)
    try:
        bundle_tar, manifest = build_bundle_from_stdin(WORK, bundle_stdin=args.bundle_stdin)
        md5_manifest = WORK / 'md5sum.txt'
        run(['xorriso', '-osirrox', 'on', '-indev', str(BASE),
             '-extract', '/md5sum.txt', str(md5_manifest)])
        changes = {'code-swarm-enrollment.tar': bundle_tar}
        md5_manifest.write_text(patch_checksums(md5_manifest.read_text(), changes, 'md5'))
        manifests = {'md5sum.txt': md5_manifest}
        sha_manifest = WORK / 'sha256sum.txt'
        extracted = subprocess.run(
            ['xorriso', '-osirrox', 'on', '-indev', str(BASE),
             '-extract', '/sha256sum.txt', str(sha_manifest)],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
        )
        if sha_manifest.exists():
            assert extracted.returncode == 0
            sha_manifest.write_text(patch_checksums(sha_manifest.read_text(), changes, 'sha256'))
            manifests['sha256sum.txt'] = sha_manifest
        output = WORK / 'output'
        output.mkdir(mode=0o700)
        iso = output / 'code-swarm-private-amd64.iso'
        cmd = ['xorriso', '-indev', str(BASE), '-outdev', str(iso), '-boot_image', 'any', 'replay']
        for name, path in {**changes, **manifests}.items():
            cmd += ['-map', str(path), '/' + name]
        run(cmd + ['-commit', '-end'])
        iso.chmod(0o600)
        (output / 'SHA256SUMS').write_text(digest(iso) + '  ' + iso.name + '\n')
        (output / 'REVOKE.md').write_text(enr.render_revoke_md(manifest), encoding='utf-8')
        (output / 'REVOKE.md').chmod(0o600)
        for p in WORK.iterdir():
            if p != output:
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    except BaseException:
        shutil.rmtree(WORK, ignore_errors=True)
        raise


if __name__ == '__main__':
    try:
        main()
    except BaseException:
        print('Private remaster failed; no enrollment was attempted. Review builder state and revoke credentials if needed.', file=sys.stderr)
        raise SystemExit(1)

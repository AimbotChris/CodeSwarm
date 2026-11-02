#!/usr/bin/env python3
"""Create a signed, expiring APT snapshot locally; does not upload it."""
import argparse
from datetime import datetime, timedelta, timezone
from email.utils import format_datetime
from pathlib import Path
import re
import shutil
import subprocess
import tempfile


def build(packages, output, fingerprint):
    if not re.fullmatch(r'[A-Fa-f0-9]{40}', fingerprint):
        raise ValueError('Supply the full fingerprint of your existing release signing key.')
    if output.exists(): raise ValueError('Use a new output directory for each repository snapshot.')
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent) as temp:
        root = Path(temp); pool = root / 'pool/main'; pool.mkdir(parents=True)
        for package in packages:
            if not re.fullmatch(r'[A-Za-z0-9_.+~%-]+\.deb', package.name): raise ValueError('Unexpected package filename')
            shutil.copyfile(package, pool / package.name)
        index = root / 'dists/stable/main/binary-amd64'; index.mkdir(parents=True)
        result = subprocess.run(['apt-ftparchive', 'packages', 'pool'], cwd=root, check=True, capture_output=True)
        (index / 'Packages').write_bytes(result.stdout)
        release = root / 'dists/stable/Release'
        hashes = subprocess.run(['apt-ftparchive', 'release', 'dists/stable'], cwd=root, check=True, capture_output=True).stdout
        expires = format_datetime(datetime.now(timezone.utc) + timedelta(days=14), usegmt=True)
        release.write_bytes(('Origin: CodeSwarm\nLabel: CodeSwarm\nSuite: stable\nCodename: stable\nArchitectures: amd64\nComponents: main\nValid-Until: ' + expires + '\n').encode() + hashes)
        for args, target in [(['--clearsign'], 'InRelease'), (['--armor', '--detach-sign'], 'Release.gpg')]:
            subprocess.run(['gpg', '--batch', '--yes', '--local-user', fingerprint, '--output', str(release.with_name(target)), *args, str(release)], check=True)
        public = subprocess.run(['gpg', '--batch', '--export', fingerprint], check=True, capture_output=True).stdout
        if not public: raise ValueError('Release public key not found')
        (root / 'codeswarm-archive-keyring.gpg').write_bytes(public)
        shutil.copytree(root, output)

if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--key', required=True, help='Full fingerprint of existing release signing key')
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('packages', nargs='+', type=Path)
    args = parser.parse_args(); build(args.packages, args.output, args.key)

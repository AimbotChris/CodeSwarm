#!/usr/bin/python3
"""Destructive integration test for a fresh, snapshotted Debian 13 Lima guest only."""
import os
from pathlib import Path
import runpy
import shutil
import socket
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = 'code-swarm-management'


def run(*args, failure=False, **kwargs):
    result = subprocess.run(args, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, **kwargs)
    if (result.returncode == 0) == failure:
        raise RuntimeError(f'{args[0]} unexpected exit {result.returncode}: {result.stdout[-2000:]}')
    return result.stdout.strip()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def snapshots(base):
    # Nothing from the signing directory is served or installed.
    with tempfile.TemporaryDirectory(dir=base) as home:
        env = dict(os.environ, GNUPGHOME=home)
        def gpg(*args):
            return run('gpg', '--batch', *args, env=env)
        for name in ('release', 'stranger'):
            gpg('--passphrase', '', '--quick-generate-key',
                f'Synthetic {name} <{name}@example.invalid>', 'ed25519', 'sign', '1d')
        fingerprint = next(line.split(':')[9] for line in
                           gpg('--with-colons', '--list-keys', 'release@example.invalid').splitlines()
                           if line.startswith('fpr:'))
        gpg('--output', base/'other.gpg', '--export', 'stranger@example.invalid')
        packages = []
        for i in range(1, 5):
            version = f'0.3.{i}~lab1'
            deb = base/f'{PACKAGE}_{version}_all.deb'
            stage = base/f'stage{i}'
            run('python3', ROOT/'packaging/build-deb.py', '--version', version,
                '--stage-only', '--output', stage)
            if i == 3:
                # Signed but defective. Interrupt configuration after unpack.
                (stage/'DEBIAN/postinst').write_text('#!/bin/sh\necho LAB_INTERRUPTION >&2\nkill -TERM $$\n')
            run('dpkg-deb', '--root-owner-group', '--build', stage, deb)
            packages.append(deb)
            run('python3', ROOT/'packaging/publish-repository.py', '--key', fingerprint,
                '--output', base/str(i), *packages, env=env)
        for name in ('tampered', 'expired'):
            shutil.copytree(base/'1', base/name)
        bad = base/'tampered/dists/stable/InRelease'
        bad.write_bytes(bad.read_bytes().replace(b'Label: CodeSwarm', b'Label: Modified'))
        release = base/'expired/dists/stable/Release'
        release.write_text(''.join('Valid-Until: Sat, 01 Jan 2000 00:00:00 GMT\n'
                                   if line.startswith('Valid-Until:') else line
                                   for line in release.read_text().splitlines(True)))
        gpg('--yes', '--local-user', fingerprint, '--output', release.with_name('InRelease'),
            '--clearsign', release)
        run('gpgconf', '--kill', 'all', env=env)


def fixture(base):
    # The cloud guest has no vendor repository or greeter. Model their presence
    # without starting either service or pairing a device.
    control = base/'stub/DEBIAN'
    control.mkdir(parents=True)
    (control/'control').write_text("""Package: cs-lab-stub
Provides: tailscale
Version: 1
Architecture: all
Maintainer: Synthetic <fixture@example.invalid>
Description: Disposable dependency fixture
""")
    run('dpkg-deb', '--root-owner-group', '--build', control.parent, base/'stub.deb')
    run('sudo', 'dpkg', '-i', base/'stub.deb')
    paths = ['/home/lab/.t3/userdata/settings.json', '/home/lab/projects/example/edit',
             '/home/lab/.config/synthetic/account', '/etc/codex-remote/owner',
             '/etc/code-swarm/computer-name', '/etc/nginx/sites-available/code-swarm-desktop',
             '/etc/systemd/system/code-swarm-greeter-vnc.service', '/usr/local/bin/code-swarm-home']
    for i, path in enumerate(paths):
        src = base/f'fixture{i}'
        src.write_text(f'# synthetic fixture {i}\n')
        run('sudo', 'install', '-D', '-m', '0644', src, path)
    return paths[:-1] + ['/etc/machine-id', '/etc/passwd', '/etc/shadow']


def exercise(base, port):
    source = base/'lab.sources'
    options = ['-o', f'Dir::Etc::sourcelist={source}', '-o', 'Dir::Etc::sourceparts=-',
               '-o', f'Dir::State::lists={base}/lists', '-o', f'Dir::Cache::archives={base}/archives',
               '-o', f'Acquire::https::127.0.0.1::CaInfo={base}/cert.crt',
               '-o', 'Acquire::Check-Valid-Until=true',
               '-o', 'Dpkg::Options::=--force-confold']
    for folder in ('lists', 'archives'):
        (base/folder).mkdir()
    def apt(*args, **kwargs):
        return run('sudo', 'env', 'LC_ALL=C', 'apt-get', *options, *args, **kwargs)
    check = runpy.run_path(str(ROOT/'product/code-swarm-update-helper'))['command']('check')
    def refresh(**kwargs):
        return apt(*check[1:], **kwargs)

    key = base/'lab.gpg'
    shutil.copyfile(base/'1/codeswarm-archive-keyring.gpg', key)
    key.chmod(0o644)
    def switch(name, trust=key):
        new = base/'next'
        new.symlink_to(base/name)
        new.replace(base/'www/current')
        source.write_text(f"""Types: deb
URIs: https://127.0.0.1:{port}/current
Suites: stable
Components: main
Architectures: amd64
Signed-By: {trust}
""")
    for name, trust, diagnostic in [('tampered', key, ('bad signature', 'bad digest', 'message has been manipulated', 'signature does not verify')),
                                    ('1', base/'other.gpg', ('missing key', 'no_pubkey', 'public key')),
                                    ('expired', key, ('expired',))]:
        switch(name, trust)
        output = refresh(failure=True)
        require('permission denied' not in output.lower()
                and any(value in output.lower() for value in diagnostic), output)
        print('PASS rejected', name if trust == key else 'untrusted key', flush=True)
    paths = fixture(base)
    def digest():
        return run('sudo', 'sha256sum', *paths)
    original = digest()
    for i in range(1, 5):
        switch(str(i))
        refresh()
        args = ['-y', '--no-remove', 'install' if i == 1 else 'upgrade']
        if i == 1:
            args.append(PACKAGE)
        if i == 2:
            # A previously valid list must not make a failed scheduled check succeed.
            switch('tampered')
            failure = refresh(failure=True)
            require('signature' in failure.lower() or 'digest' in failure.lower(), failure)
            print('PASS rejected tampering with cached indexes', flush=True)
            switch(str(i))
            refresh()
            apt('--download-only', *args)
            require(any((base/'archives').glob(f'{PACKAGE}_0.3.2*deb')), 'missing download')
            require(run('dpkg-query', '-W', '-f=${Version}', PACKAGE) == '0.3.1~lab1', 'download installed')
        output = apt(*args, failure=i == 3)
        status = run('dpkg-query', '-W', '-f=${Status} ${Version}', PACKAGE)
        state = 'half-configured' if i == 3 else 'installed'
        require(status == f'install ok {state} 0.3.{i}~lab1', status + output[-1000:])
        if i == 3:
            require('LAB_INTERRUPTION' in output, output)
        require(original == digest(), 'fixture changed')
        run('cmp', '/usr/share/code-swarm/fleet/server.py', ROOT/'fleet/server.py')
        run('cmp', '/usr/local/libexec/code-swarm-update-helper', ROOT/'product/code-swarm-update-helper')
        backup = '/var/backups/code-swarm-management/initial/usr/local/bin/code-swarm-home'
        run('sudo', 'cmp', backup, base/'fixture7')
        require(run('systemctl', 'is-enabled', 'code-swarm-update-download.timer') == 'enabled',
                'download timer disabled')
        run('systemctl', 'is-active', 'code-swarm-update-download.timer')
        print('PASS', status, 'state preserved', flush=True)
    require(not run('sudo', 'dpkg', '--audit'), 'dpkg audit failed')


def main():
    require(os.getuid() != 0 and run('systemd-detect-virt') == 'qemu'
            and run('hostname').startswith('lima-cs-proof-')
            and run('dpkg', '--print-architecture') == 'amd64'
            and Path('/etc/debian_version').read_text().startswith('13.')
            and Path('/run/cs-lab-snapshot-confirmed').is_file(), 'Fresh snapshotted lab guest required')
    for path in ('/etc/codex-remote', '/home/lab', '/etc/code-swarm',
                 '/usr/local/bin/code-swarm-home', '/etc/systemd/system/code-swarm-greeter-vnc.service',
                 '/etc/nginx/sites-available/code-swarm-desktop'):
        require(not os.path.lexists(path), 'Restore a clean snapshot first')
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        snapshots(base)
        base.chmod(0o755)
        (base/'www').mkdir()
        run('openssl', 'req', '-x509', '-newkey', 'rsa:2048', '-nodes', '-days', '1',
            '-subj', '/CN=127.0.0.1', '-addext', 'subjectAltName=IP:127.0.0.1',
            '-keyout', base/'tls.key', '-out', base/'cert.crt')
        with socket.socket() as sock:
            sock.bind(('127.0.0.1', 0))
            port = sock.getsockname()[1]
        config = base/'nginx.conf'
        config.write_text(f"""pid {base}/nginx.pid;
events {{}}
http {{
    access_log off;
    server {{
        listen 127.0.0.1:{port} ssl;
        ssl_certificate {base}/cert.crt;
        ssl_certificate_key {base}/tls.key;
        root {base}/www;
        if_modified_since off;
    }}
}}
""")
        server = subprocess.Popen(['/usr/sbin/nginx', '-p', base, '-c', config, '-g', 'daemon off;'])
        try:
            for _ in range(100):
                if (base/'nginx.pid').exists():
                    break
                time.sleep(.05)
            require(server.poll() is None, 'lab HTTPS failed')
            exercise(base, port)
        finally:
            server.terminate()
            server.wait(timeout=5)
            for folder in ('lists', 'archives'):
                if (base/folder).exists():
                    run('sudo', 'chown', '-R', str(os.getuid()), base/folder)


if __name__ == '__main__':
    main()

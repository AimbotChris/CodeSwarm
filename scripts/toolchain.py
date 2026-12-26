#!/usr/bin/env python3
"""Fetch and stage the checksum-verified amd64 inputs in config/toolchain.json."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import inspect
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tarfile


def digest(path):
    hasher = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(4 * 1024 * 1024), b''):
            hasher.update(block)
    return hasher.hexdigest()


def verified(source, item):
    path = source / 'vendor' / item['file']
    if digest(path) != item['sha256']:
        raise RuntimeError('Toolchain checksum mismatch: ' + item['name'])
    return path


def selected_manifest(source):
    selection = runpy.run_path(str(source / 'builder/recipe.py'))['load'](source)
    manifest = json.loads((source / 'config/toolchain.json').read_text())
    selected = set(selection['tools'])
    def included(item):
        owner = {'t3-license': 't3', 'codex-license': 'codex', 'codex-notice': 'codex',
                 'opencode-license': 'opencode'}.get(item['name'], item['name'])
        # Unknown notices stay with the source's reviewed bundle; never execute them.
        return owner in selected or (item['kind'] == 'notice' and owner not in {'t3', 'codex', 'opencode'})
    return {**manifest, 'inputs': [item for item in manifest['inputs'] if included(item)]}


def resolve_t3(source, manifest, *, refresh):
    """Only fetch resolves latest. Stage reconstructs exact inputs from the successful fetch."""
    if not any(i['name'] == 't3' and i.get('version') == 'latest' for i in manifest['inputs']):
        return None
    resolver = runpy.run_path(str(source / 'product/codeswarm_t3.py'))
    lock = source / 'vendor/t3-release.json'
    if refresh:
        lock.unlink(missing_ok=True)
        archive = resolver['latest']()
    else:
        if not lock.is_file():
            raise RuntimeError('Run toolchain.py fetch before staging T3.')
        data = json.loads(lock.read_text())
        archive = resolver['archive_input'](data['version'], data['sha256'])
    for item in manifest['inputs']:
        if item['name'] == 't3':
            item.update(archive)
        elif item['name'] == 't3-license':
            item.update(version=archive['version'], url=resolver['LICENSE'].format(archive['version']))
    return archive


def _link_or_copy(source_path, destination_path):
    destination_path.unlink(missing_ok=True)
    try:
        os.link(source_path, destination_path)
    except OSError:
        shutil.copy2(source_path, destination_path)


def fetch(source, cache):
    cache.mkdir(parents=True, exist_ok=True)
    (source / 'vendor').mkdir(exist_ok=True)
    manifest = selected_manifest(source)
    archive = resolve_t3(source, manifest, refresh=True)
    items = manifest['inputs']

    def fetch_one(item):
        path = cache / item['file']
        if not path.exists() or digest(path) != item['sha256']:
            part = path.with_name(path.name + '.part')
            subprocess.run(['curl', '--proto', '=https', '--proto-redir', '=https',
                            '--tlsv1.2', '-fL', '--retry', '3', item['url'], '-o', str(part)], check=True)
            if digest(part) != item['sha256']:
                part.unlink()
                raise RuntimeError('Toolchain checksum mismatch: ' + item['name'])
            part.replace(path)
        _link_or_copy(path, source / 'vendor' / item['file'])

    with ThreadPoolExecutor(max_workers=min(4, max(1, len(items)))) as pool:
        list(pool.map(fetch_one, items))
    if archive:
        (source / 'vendor/t3-release.json').write_text(json.dumps(archive) + '\n')


def extract(archive, destination):
    # Reject links/devices and traversal before extracting any archive member.
    with tarfile.open(archive) as tar:
        members = tar.getmembers()
        for member in members:
            path = Path(member.name)
            if path.is_absolute() or '..' in path.parts or not (member.isfile() or member.isdir()):
                raise RuntimeError('Unsafe toolchain archive member')
        destination.mkdir(parents=True, exist_ok=True)
        kwargs = {'members': members}
        if 'filter' in inspect.signature(tar.extractall).parameters:
            kwargs['filter'] = 'data'
        tar.extractall(destination, **kwargs)


def stage(source, build):
    manifest = selected_manifest(source)
    if manifest['architecture'] != 'amd64':
        raise RuntimeError('Only amd64 toolchain inputs are qualified')
    resolve_t3(source, manifest, refresh=False)
    # Validate every input before writing the image tree.
    paths = [(item, verified(source, item)) for item in manifest['inputs']]
    root = build / 'config/includes.chroot'
    for item, archive in paths:
        if item['kind'] == 'notice':
            notices = root / 'usr/share/doc/code-swarm/vendor'
            notices.mkdir(parents=True, exist_ok=True)
            shutil.copy2(archive, notices / item['file'])
            continue
        if item['kind'] == 'deb':
            packages = build / 'config/packages.chroot'
            packages.mkdir(parents=True, exist_ok=True)
            shutil.copy2(archive, packages / item['file'])
            continue
        dest = root / 'opt/code-swarm/tools' / item['name']
        if dest.exists():
            raise RuntimeError('Refusing to overwrite staged tool: ' + item['name'])
        extract(archive, dest)
        member = item.get('member') or {'codex': 'bin/codex', 'claude': 'package/claude',
                                         'opencode': 'opencode'}.get(item['name'])
        if not member:
            raise RuntimeError('Missing tool executable path: ' + item['name'])
        relative = Path(member)
        if relative.is_absolute() or '..' in relative.parts:
            raise RuntimeError('Unsafe tool executable path: ' + item['name'])
        executable = dest / relative
        if not executable.is_file():
            raise RuntimeError('Missing tool executable: ' + item['name'])
        executable.chmod(0o755)
        link = root / 'usr/local/bin' / item['name']
        link.parent.mkdir(parents=True, exist_ok=True)
        link.symlink_to('/' + str(executable.relative_to(root)))
    target = root / 'usr/share/code-swarm/toolchain.json'
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(manifest, indent=2) + '\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['fetch', 'stage'])
    parser.add_argument('--source', type=Path, default=Path(__file__).resolve().parents[1])
    parser.add_argument('--cache', type=Path, default=Path('/var/cache/code-swarm-inputs'))
    parser.add_argument('--build', type=Path, default=Path('/work/build'))
    args = parser.parse_args()
    if args.action == 'fetch':
        fetch(args.source, args.cache)
    else:
        stage(args.source, args.build)

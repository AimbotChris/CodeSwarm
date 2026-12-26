"""Resolve the official stable T3 Linux server once per build or update."""
import json
import re
import urllib.request

LATEST = 'https://api.github.com/repos/pingdotgg/t3code/releases/latest'
RELEASES = 'https://github.com/pingdotgg/t3code/releases/download'
LICENSE = 'https://raw.githubusercontent.com/pingdotgg/t3code/{}/LICENSE'


def version_number(tag):
    if not isinstance(tag, str) or not re.fullmatch(r'v[0-9]{1,9}\.[0-9]{1,9}\.[0-9]{1,9}', tag):
        raise ValueError('Expected a stable T3 release tag.')
    return tuple(map(int, tag[1:].split('.')))


def archive_input(tag, sha256):
    version_number(tag)
    if not isinstance(sha256, str) or not re.fullmatch('[0-9a-f]{64}', sha256):
        raise ValueError('Missing or invalid T3 release SHA-256.')
    name = f't3-{tag[1:]}-linux-x64.tar.gz'
    return dict(name='t3', kind='tar', version=tag, file=name, sha256=sha256,
                url=f'{RELEASES}/{tag}/{name}', member='t3-linux-x64/t3')


def latest():
    request = urllib.request.Request(LATEST, headers={'User-Agent': 'CodeSwarm-T3/1.0'})
    with urllib.request.urlopen(request, timeout=15) as response:
        if response.geturl() != LATEST:
            raise ValueError('Unexpected T3 release metadata redirect.')
        release = json.loads(response.read(1024 * 1024))
    if release.get('draft') is not False or release.get('prerelease') is not False:
        raise ValueError('Expected a published stable T3 release.')
    tag = release.get('tag_name')
    version_number(tag)
    assets = [a for a in release['assets'] if a.get('name') == f't3-{tag[1:]}-linux-x64.tar.gz']
    if len(assets) != 1 or assets[0].get('state') != 'uploaded':
        raise ValueError('Expected one published T3 Linux x64 archive.')
    asset = assets[0]
    digest = asset.get('digest')
    if not isinstance(digest, str) or not digest.startswith('sha256:'):
        raise ValueError('Missing T3 release SHA-256.')
    item = archive_input(tag, digest[7:])
    if asset.get('browser_download_url') != item['url']:
        raise ValueError('Unexpected T3 release asset URL.')
    return item

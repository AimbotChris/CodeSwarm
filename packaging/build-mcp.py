#!/usr/bin/env python3
"""Package the portable stdio controller and skill from public source only."""
import argparse
import hashlib
from pathlib import Path
import zipfile

ROOT = Path(__file__).resolve().parents[1]


def archive(path, entries):
    with zipfile.ZipFile(path, 'x', compression=zipfile.ZIP_DEFLATED) as out:
        for name, data in entries.items():
            info = zipfile.ZipInfo(name)
            info.external_attr = 0o100644 << 16
            out.writestr(info, data, compress_type=zipfile.ZIP_DEFLATED)


def build(directory):
    directory.mkdir(parents=True, exist_ok=True)
    files = {name: (ROOT / name).read_bytes() for name in
             ('fleet/__init__.py', 'fleet/mcp.py', 'fleet/worker.py', 'fleet/server.py',
              'fleet/contract.py', 'LICENSE', 'docs/FLEET-MCP.md')}
    files['__main__.py'] = b'from fleet.mcp import main\nif __name__ == "__main__": main()\n'
    archive(directory / 'codeswarm-mcp.pyz', files)
    skill = {'codeswarm/' + name: (ROOT / 'skills/codeswarm' / name).read_bytes()
             for name in ('SKILL.md', 'agents/openai.yaml')}
    skill['codeswarm/LICENSE'] = files['LICENSE']
    archive(directory / 'codeswarm-skill.zip', skill)
    for name in ('codeswarm-mcp.pyz', 'codeswarm-skill.zip'):
        print(hashlib.sha256((directory / name).read_bytes()).hexdigest(), ' ' + name)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    build(parser.parse_args().directory)

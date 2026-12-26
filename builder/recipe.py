#!/usr/bin/env python3
"""Portable Markdown recipe validation and source packaging. No host installation."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import re
import tarfile

ROOT = Path(__file__).resolve().parents[1]
LABELS = {'ChatGPT': 'chatgpt', 'T3 Code': 't3', 'Codex CLI': 'codex',
          'Claude Code': 'claude', 'OpenCode': 'opencode',
          'Development tools': 'development'}
STARTUP = {**{k: v for k, v in LABELS.items() if v != 'development'},
           'Terminal': 'terminal', 'Home only': 'none'}
DEFAULT = {'schema': 1, 'tools': list(LABELS.values()), 'startup': 't3'}
ENROLLMENT_SPEC = {
    'tailscale': ('none', 'authkey', 'oauth'),
    'wifi': bool,
    'ssh_authorized_keys': bool,
    'ssh_host_key': bool,
    'identity': bool,
    'web_access': bool,
    'unattended_single_disk': bool,
    'claude': ('none', 'setup-token', 'api-key'),
    'codex': ('none', 'api-key', 'device-auth-mint'),
    'opencode': bool,
    'github_ssh': bool,
    'github_pat': bool,
}


def validate_enrollment(section):
    if not isinstance(section, dict):
        raise ValueError('enrollment must be an object of booleans and named modes.')
    extra = set(section) - set(ENROLLMENT_SPEC)
    if extra:
        raise ValueError('Unknown enrollment options: ' + ', '.join(sorted(extra)))
    cleaned = {}
    for key, rule in ENROLLMENT_SPEC.items():
        if key not in section:
            continue
        val = section[key]
        if rule is bool:
            if type(val) is not bool:
                raise ValueError(f'Enrollment option {key} must be true or false (never a secret value).')
        else:
            if not isinstance(val, str) or val not in rule:
                raise ValueError(f'Enrollment option {key} must be one of {", ".join(rule)}.')
        cleaned[key] = val
    return cleaned


def validate_destination(value):
    """Only emit images for a supported destination, independent of the build host."""
    if not isinstance(value, dict) or set(value) - {'architecture', 'ram_gib', 'disk_gb'}:
        raise ValueError('Choose the destination CPU architecture in Step 1.')
    architecture = value.get('architecture')
    if architecture == 'arm64':
        raise ValueError('Debian supports ARM64, but CodeSwarm has no ARM64 installer or toolchain yet.')
    if architecture != 'amd64':
        raise ValueError('This CodeSwarm image requires a 64-bit Intel or AMD destination (amd64).')
    for field in ('ram_gib', 'disk_gb'):
        if field in value and (type(value[field]) is not int or value[field] < 1):
            raise ValueError('Use positive whole numbers for destination memory and storage.')
    return dict(value)


def validate(value):
    if not isinstance(value, dict):
        raise ValueError('The recipe must be a JSON object.')
    required = {'schema', 'tools', 'startup'}
    optional = {'enrollment', 'agent_mode', 'tuning', 'destination'}
    if not required <= set(value) or set(value) - (required | optional):
        raise ValueError('The recipe must contain only schema, tools, startup, and optional destination/enrollment/agent_mode/tuning.')
    if type(value['schema']) is not int or value['schema'] != 1:
        raise ValueError('Unsupported recipe version.')
    tools = value['tools']
    if not isinstance(tools, list) or any(not isinstance(n, str) or n not in LABELS.values() for n in tools):
        raise ValueError('Choose only tools listed in BUILD-MY-ISO.md.')
    if len(tools) != len(set(tools)):
        raise ValueError('A tool is listed more than once.')
    startup = value['startup']
    if not isinstance(startup, str) or startup not in STARTUP.values():
        raise ValueError('Choose a listed Open at login option.')
    if startup not in {'terminal', 'none'} and startup not in tools:
        raise ValueError('The tool chosen to open at login must also be checked.')
    if 't3' in tools and not {'codex', 'claude', 'opencode'} & set(tools):
        raise ValueError('Check at least one provider for T3 Code: Codex CLI, Claude Code or OpenCode.')
    result = {'schema': 1, 'tools': [n for n in LABELS.values() if n in tools], 'startup': startup}
    if 'destination' in value:
        result['destination'] = validate_destination(value['destination'])
    if 'enrollment' in value:
        result['enrollment'] = validate_enrollment(value['enrollment'])
    for flag in ('agent_mode', 'tuning'):
        if flag in value:
            if type(value[flag]) is not bool:
                raise ValueError(flag + ' must be true or false.')
            result[flag] = value[flag]
    return result


def read(path):
    if path.stat().st_size > 65536:
        raise ValueError('Recipe is too large. Use the short project template.')
    text = path.read_text(encoding='utf-8-sig')
    if path.suffix.lower() == '.json':
        return validate(json.loads(text))
    sections = re.findall(r'<!-- codeswarm-tools:start -->(.*?)<!-- codeswarm-tools:end -->', text, re.S)
    if len(sections) != 1:
        raise ValueError('Use the tool checklist in BUILD-MY-ISO.md.')
    choices = re.findall(r'^- \[([ xX])\] (.+?)\s*$', sections[0], re.M)
    if len(choices) != len(LABELS) or {label for _, label in choices} != set(LABELS):
        raise ValueError('Keep each checklist label once; change only the checkbox marks.')
    startups = re.findall(r'^Open at login: (.+?)\s*$', text, re.M)
    if len(startups) != 1 or startups[0] not in STARTUP:
        raise ValueError('Set one Open at login line to a listed option.')
    return validate({'schema': 1, 'tools': [LABELS[label] for mark, label in choices if mark.lower() == 'x'],
                     'startup': STARTUP[startups[0]]})


def load(source):
    path = source / 'config/workflow.json'
    return read(path) if path.exists() else validate(DEFAULT)


def source_paths(root=ROOT):
    result = []
    for name in (root / 'builder/source-files.txt').read_text().splitlines():
        if not name or name.startswith('#'):
            continue
        rel = Path(name)
        if rel.is_absolute() or '..' in rel.parts:
            raise ValueError('Unsafe source manifest path.')
        path = root / rel
        if not path.is_file() or any((root / Path(*rel.parts[:i])).is_symlink() for i in range(1, len(rel.parts) + 1)):
            raise ValueError('Source inputs must be regular files without symlink ancestors.')
        result.append((path, name))
    return result


def bundle(destination, selection, root=ROOT):
    selection = validate(selection)
    if 'destination' in selection:
        # Per-box inventory stays in Studio's local recipe. A clean image is reusable.
        selection['destination'] = {'architecture': selection['destination']['architecture']}
    paths = source_paths(root)
    if any(n in {'config/workflow.json', 'source-sha256.json'} for _, n in paths):
        raise ValueError('Generated recipe and source hashes must not be in the source allowlist.')
    modes = {name: (0o755 if path.stat().st_mode & 0o111 else 0o644) for path, name in paths}
    data = {name: path.read_bytes() for path, name in paths}
    data['config/workflow.json'] = (json.dumps(selection, indent=2) + '\n').encode()
    hashes = {name: hashlib.sha256(content).hexdigest() for name, content in data.items()}
    data['source-sha256.json'] = (json.dumps(hashes, indent=2) + '\n').encode()
    # Exclusive creation; never overwrite a user's existing archive.
    with destination.open('xb') as stream, tarfile.open(fileobj=stream, mode='w') as tar:
        for name, content in data.items():
            info = tarfile.TarInfo(name)
            info.size = len(content)
            info.mode = modes.get(name, 0o644)
            tar.addfile(info, io.BytesIO(content))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('action', choices=['check', 'bundle', 'check-tool'])
    parser.add_argument('tool', nargs='?', choices=list(LABELS.values()))
    parser.add_argument('--recipe', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.action == 'check-tool':
        if args.tool is None:
            parser.error('check-tool requires a tool')
        raise SystemExit(0 if args.tool in load(ROOT)['tools'] else 1)
    if args.recipe is None:
        parser.error('--recipe is required')
    selection = read(args.recipe)
    if args.action == 'check':
        print(json.dumps(selection, indent=2))
    else:
        if args.output is None:
            parser.error('bundle requires --output pointing to a new archive')
        bundle(args.output, selection)
        print('Prepared local build source: ' + str(args.output))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError) as error:
        raise SystemExit('Recipe stopped: ' + str(error))

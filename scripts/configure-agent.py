#!/usr/bin/env python3
"""Agent resilience, filesystem tuning, WAN-deny firewall, and virtual screens overlay."""
from pathlib import Path
import runpy


def configure(source, root):
    selection = runpy.run_path(str(source / 'builder/recipe.py'))['load'](source)
    dest = root / 'config/includes.chroot'

    def put(path, text, mode=0o644):
        target = dest / path
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding='utf-8')
        target.chmod(mode)

    # Packages for per-session virtual screens, desktop MCP tools, security-only updates, and opt-in WAN firewall.
    pkg_list = root / 'config/package-lists/agent.list.chroot'
    pkg_list.parent.mkdir(parents=True, exist_ok=True)
    pkg_list.write_text('xvfb\nxauth\nxdotool\nscrot\nnftables\nunattended-upgrades\n', encoding='utf-8')

    # On-box agent instructions & open-ports drop-in directory.
    put('etc/code-swarm/AGENTS.md', (source / 'config/on-box/AGENTS.md').read_text(encoding='utf-8'))
    put('etc/code-swarm/nftables/code-swarm-agent.nft',
        (source / 'config/nftables/code-swarm-agent.nft').read_text(encoding='utf-8'), 0o644)
    put('etc/code-swarm/open-ports.d/README',
        'Add owner-approved nftables input rules here as *.nft files when Agent Mode firewall is enabled.\n')

    # Image-time agent filesystem tuning when requested by recipe (default off for workstations).
    if selection.get('tuning'):
        put('etc/sysctl.d/60-code-swarm-tuning.conf',
            '# Agent filesystem and browser sandbox tuning (recipe opt-in).\n'
            'fs.inotify.max_user_watches = 524288\n'
            'fs.inotify.max_user_instances = 1024\n'
            'kernel.unprivileged_userns_clone = 1\n')


if __name__ == '__main__':
    configure(Path('/work'), Path('/work/build'))

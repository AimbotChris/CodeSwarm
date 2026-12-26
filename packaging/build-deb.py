#!/usr/bin/env python3
"""Build the management migration/update package. Run dpkg-deb on Debian."""
import argparse
from pathlib import Path
import re
import runpy
import shutil
import subprocess
import tempfile

SOURCE = Path(__file__).resolve().parents[1]

def stage(destination, version):
    if not re.fullmatch(r'[0-9][A-Za-z0-9.+~]*', version):
        raise ValueError('Use a Debian package version beginning with a digit.')
    runpy.run_path(str(SOURCE / 'scripts/configure-management.py'))['payload'](SOURCE, destination)
    for name in ('code-swarm-connect', 'code-swarm-home', 'code-swarm-inventory', 'code-swarm-status-broker'):
        target = destination / 'usr/local/bin' / name
        shutil.copyfile(SOURCE / 'product' / name, target); target.chmod(0o755)
    shutil.copyfile(SOURCE / 'LICENSE', destination / 'usr/share/code-swarm/LICENSE')
    control = destination / 'DEBIAN'; control.mkdir()
    (control / 'control').write_text(f'''Package: code-swarm-management
Version: {version}
Architecture: all
Maintainer: CodeSwarm maintainers
Depends: dbus-user-session, network-manager, network-manager-gnome, wpasupplicant, iw, rfkill, pciutils, usbutils, python3, python3-tk, python3-apt, python3-qrcode, xterm, pkexec, polkitd, tailscale, nginx-light, apache2-utils, tigervnc-scraping-server, tigervnc-tools, novnc, websockify, sudo, nftables, unattended-upgrades
Recommends: xvfb, xauth, xdotool, scrot
Section: admin
Priority: optional
Description: CodeSwarm private desktop and owner-controlled updates
 Management overlay for existing Debian 13 CodeSwarm installations.
''')
    (control / 'conffiles').write_text('/etc/nginx/sites-available/code-swarm-desktop\n')
    files = [str(p.relative_to(destination)) for p in destination.rglob('*') if p.is_file() and 'DEBIAN' not in p.parts]
    # The list is generated only from our explicit payload, never from the host filesystem.
    quoted = ' '.join("'" + name + "'" for name in sorted(files))
    (control / 'preinst').write_text('''#!/bin/sh
set -eu
. /etc/os-release
[ "$ID" = debian ] && [ "$VERSION_ID" = 13 ] || { echo 'Requires an installed Debian 13 CodeSwarm worker.' >&2; exit 1; }
[ -f /etc/systemd/system/code-swarm-greeter-vnc.service ] || [ -f /usr/lib/systemd/system/code-swarm-greeter-vnc.service ] || { echo 'Install the CodeSwarm base image before this migration package.' >&2; exit 1; }
# Preserve a first-migration copy of image-owned files before dpkg takes ownership.
if ! dpkg-query -W -f='${Status}' code-swarm-management 2>/dev/null | grep -q 'install ok installed'; then
 backup=/var/backups/code-swarm-management/initial
 install -d -m 700 "$backup"
 for file in ''' + quoted + '''; do
  if [ -e "/$file" ] || [ -L "/$file" ]; then
   target="$backup/$file"
   if [ ! -e "$target" ] && [ ! -L "$target" ]; then
    install -d -m 700 "$(dirname "$target")"
    cp -a "/$file" "$target"
   fi
  fi
 done
fi
''')
    (control / 'postinst').write_text('''#!/bin/sh
set -eu
systemctl daemon-reload
systemctl enable --now code-swarm-update-download.timer
if [ -L /usr/local/bin/t3 ] && [ -f /usr/share/code-swarm/toolchain.json ]; then
 systemctl enable --now code-swarm-t3-update.timer
fi
# Do not enroll, enable sharing, restart desktop/provider services, or reboot.
# An enabled reconciler adopts updated code on its next timer invocation.
echo 'CodeSwarm management installed. Open Private desktop setup to approve sharing.'
''')
    (control / 'prerm').write_text('''#!/bin/sh
set -eu
if [ "$1" = remove ]; then
 systemctl disable --now code-swarm-update-download.timer code-swarm-t3-update.timer code-swarm-remote.timer
 systemctl stop code-swarm-t3-update.service
 if [ -e /etc/codex-remote/automatic ]; then
  systemctl stop code-swarm-greeter-vnc.service codex-websockify.service code-swarm-status-broker.service
 fi
fi
''')
    for name in ('preinst', 'postinst', 'prerm'): (control / name).chmod(0o755)

def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--version', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--stage-only', action='store_true')
    args = parser.parse_args()
    if args.stage_only:
        args.output.mkdir(parents=True, exist_ok=False); stage(args.output, args.version)
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp) / 'package'; root.mkdir(); stage(root, args.version)
            subprocess.run(['dpkg-deb', '--root-owner-group', '--build', str(root), str(args.output.resolve())], check=True)

if __name__ == '__main__': main()

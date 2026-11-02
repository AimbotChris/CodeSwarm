#!/usr/bin/env python3
"""Final image overlay and shared payload for the CodeSwarm management package."""
from pathlib import Path


def payload(source, destination):
    def put(name, text, mode=0o644):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text); path.chmod(mode)
    for name in ('code-swarm-remote-helper', 'code-swarm-update-helper', 'code-swarm-name-helper'):
        put('usr/local/libexec/' + name, (source / 'product' / name).read_text(), 0o755)
    put('usr/local/bin/code-swarm-desktop-setup', (source / 'product/code-swarm-desktop-setup').read_text(), 0o755)
    put('usr/local/bin/code-swarm-name', (source / 'product/code-swarm-name').read_text(), 0o755)
    put('usr/share/polkit-1/actions/com.codeswarm.name.policy', '''<?xml version="1.0" encoding="UTF-8"?>
<policyconfig><action id="com.codeswarm.name"><description>Name this computer</description><message>Approve this computer name</message><defaults><allow_any>no</allow_any><allow_inactive>no</allow_inactive><allow_active>auth_admin</allow_active></defaults><annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/code-swarm-name-helper</annotate></action></policyconfig>
''')
    for name in ('desktop.html', 'desktop.css', 'desktop.js', 'keys.mjs'):
        put('usr/share/code-swarm/desktop/' + name, (source / 'product/desktop' / name).read_text())
    put('usr/share/polkit-1/actions/com.codeswarm.remote.policy', '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN" "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig><action id="com.codeswarm.remote"><description>Configure private desktop sharing</description><message>Approve private desktop sharing for this computer</message><defaults><allow_any>no</allow_any><allow_inactive>no</allow_inactive><allow_active>auth_admin</allow_active></defaults><annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/code-swarm-remote-helper</annotate></action></policyconfig>
''')
    put('usr/lib/systemd/system/code-swarm-remote.service', '''[Unit]
Description=Reconcile owner-approved private desktop access
After=tailscaled.service display-manager.service
[Service]
Type=oneshot
ExecStart=/usr/local/libexec/code-swarm-remote-helper reconcile
TimeoutStartSec=120
''')
    put('usr/lib/systemd/system/code-swarm-remote.timer', '''[Unit]
Description=Reconnect the approved desktop when Tailscale is available
[Timer]
OnBootSec=20
OnUnitInactiveSec=20
Unit=code-swarm-remote.service
[Install]
WantedBy=timers.target
''')
    put('etc/nginx/sites-available/code-swarm-desktop', '''server {
 listen 127.0.0.1:6080;
 server_name _;
 # Keep redirects relative behind Tailscale HTTPS; never expose loopback port 6080.
 absolute_redirect off;
 access_log off;
 error_log stderr warn;
 auth_basic "Code Swarm OS desktop";
 auth_basic_user_file /etc/codex-remote/web.htpasswd;
 root /usr/share/novnc;
 index desktop.html;
 add_header X-Frame-Options DENY always;
 add_header X-Content-Type-Options nosniff always;
 add_header Cache-Control "no-store" always;
 location = / { return 302 /desktop/desktop.html; }
 location /desktop/ { alias /usr/share/code-swarm/desktop/; types { text/html html; text/css css; text/javascript js mjs; } }
 location = /desktop-credentials { alias /etc/codex-remote/desktop-credentials.json; default_type application/json; }
 location = /code-swarm-status {
  auth_basic off;
  proxy_pass http://127.0.0.1:9071/status;
  proxy_connect_timeout 2s;
  proxy_read_timeout 4s;
 }
 location /websockify {
  proxy_pass http://127.0.0.1:6081;
  proxy_http_version 1.1;
  proxy_set_header Upgrade $http_upgrade;
  proxy_set_header Connection "upgrade";
  proxy_read_timeout 3600s;
 }
}
''')
    put('usr/local/bin/code-swarm-updates', (source / 'product/code-swarm-updates').read_text(), 0o755)
    put('usr/share/polkit-1/actions/com.codeswarm.updates.policy', '''<?xml version="1.0" encoding="UTF-8"?>
<policyconfig><action id="com.codeswarm.updates"><description>Maintain installed software</description><message>Approve software maintenance</message><defaults><allow_any>no</allow_any><allow_inactive>no</allow_inactive><allow_active>auth_admin</allow_active></defaults><annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/code-swarm-update-helper</annotate></action></policyconfig>
''')
    put('usr/lib/systemd/system/code-swarm-update-download.service', '''[Unit]
Description=Check and download signed updates without installing
After=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/libexec/code-swarm-update-helper scheduled
Nice=19
''')
    put('usr/lib/systemd/system/code-swarm-update-download.timer', '''[Unit]
Description=Daily CodeSwarm update download
[Timer]
OnCalendar=daily
RandomizedDelaySec=2h
Persistent=true
[Install]
WantedBy=timers.target
''')
    put('usr/share/applications/code-swarm-desktop-setup.desktop', '''[Desktop Entry]
Type=Application
Name=Private desktop setup
Exec=/usr/local/bin/code-swarm-desktop-setup
Categories=Settings;Network;
Terminal=false
''')
    for name in ('server.py', 'static/app.js', 'static/state.js', 'static/index.html', 'static/style.css', 'static/brand.svg'):
        put('usr/share/code-swarm/fleet/' + name, (source / 'fleet' / name).read_text())
    put('usr/share/code-swarm/COMPUTER-NAMES.md', (source / 'docs/COMPUTER-NAMES.md').read_text())
    put('usr/share/code-swarm/UPDATES.md', (source / 'docs/UPDATES.md').read_text())
    put('usr/share/code-swarm/REMOTE-ACCESS.md', (source / 'product/REMOTE-ACCESS.md').read_text())


def configure(source, root):
    destination = root / 'config/includes.chroot'
    payload(source, destination)
    target = destination / 'etc/systemd/system/timers.target.wants/code-swarm-update-download.timer'
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.is_symlink():
        target.symlink_to('/usr/lib/systemd/system/code-swarm-update-download.timer')

if __name__ == '__main__':
    configure(Path('/work'), Path('/work/build'))

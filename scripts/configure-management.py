#!/usr/bin/env python3
"""Final image overlay and shared payload for the CodeSwarm management package."""
from pathlib import Path


def payload(source, destination):
    def put(name, text, mode=0o644):
        path = destination / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text); path.chmod(mode)
    for name in ('code-swarm-mark-dark.svg', 'code-swarm-mark-dark.png', 'lockup.svg', 'ui.css', 'OFL-Poppins.txt'):
        path = destination / 'usr/share/code-swarm/brand' / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes((source / 'brand' / name).read_bytes())
        path.chmod(0o644)
    put('usr/local/bin/code-swarm', (source / 'product/code-swarm').read_text(), 0o755)
    put('usr/local/bin/codeswarm_history.py', (source / 'product/codeswarm_history.py').read_text())
    put('usr/local/bin/code-swarm-network', (source / 'product/code-swarm-network').read_text(), 0o755)
    put('usr/local/bin/codeswarm_setup.py', (source / 'product/codeswarm_setup.py').read_text())
    put('usr/local/bin/codeswarm_identity.py', (source / 'product/codeswarm_identity.py').read_text())
    put('usr/local/bin/code-swarm-session', (source / 'product/code-swarm-session').read_text(), 0o755)
    put('usr/local/bin/codeswarm_ui.py', (source / 'product/codeswarm_ui.py').read_text())
    put('usr/local/bin/code-swarm-workflow', (source / 'product/code-swarm-workflow').read_text(), 0o755)
    put('usr/local/bin/code-swarm-agent-mode', (source / 'product/code-swarm-agent-mode').read_text(), 0o755)
    put('usr/local/bin/code-swarm-spaced', (source / 'product/code-swarm-spaced').read_text(), 0o755)
    put('usr/local/bin/code-swarm-space', (source / 'product/code-swarm-space').read_text(), 0o755)
    put('usr/local/bin/code-swarm-desktop-mcp', (source / 'product/code-swarm-desktop-mcp').read_text(), 0o755)
    put('usr/local/bin/code-swarm-settings', (source / 'product/code-swarm-settings').read_text(), 0o755)
    put('usr/local/bin/code-swarm-update-tools', (source / 'product/code-swarm-update-tools').read_text(), 0o755)
    put('usr/local/bin/codeswarm_t3.py', (source / 'product/codeswarm_t3.py').read_text())
    put('usr/lib/systemd/system/code-swarm-t3-update.service', '''[Unit]
Description=Prepare the latest verified stable T3 Code for the next launch
ConditionPathIsSymbolicLink=/usr/local/bin/t3
ConditionPathExists=/usr/share/code-swarm/toolchain.json
After=network-online.target
[Service]
Type=oneshot
ExecStart=/usr/local/bin/code-swarm-update-tools sync-t3
TimeoutStartSec=15min
Nice=15
NoNewPrivileges=true
PrivateTmp=true
ProtectHome=true
ProtectSystem=strict
ReadWritePaths=/opt/code-swarm/tools /usr/local/bin -/var/lib/code-swarm
''')
    put('usr/lib/systemd/system/code-swarm-t3-update.timer', '''[Unit]
Description=Check for stable T3 Code releases
[Timer]
OnBootSec=2min
OnUnitInactiveSec=1h
RandomizedDelaySec=2min
[Install]
WantedBy=timers.target
''')
    put('usr/local/bin/code-swarm-config-update', (source / 'product/code-swarm-config-update').read_text(), 0o755)
    put('usr/share/code-swarm/codeswarm_space_env.sh', (source / 'product/codeswarm_space_env.sh').read_text(), 0o644)
    for name in ('code-swarm-remote-helper', 'code-swarm-update-helper', 'code-swarm-name-helper', 'code-swarm-agent-mode-helper', 'code-swarm-settings-admin'):
        put('usr/local/libexec/' + name, (source / 'product' / name).read_text(), 0o755)
    for name in ('index.html', 'app.js', 'style.css'):
        put('usr/share/code-swarm/settings/' + name, (source / 'product/settings' / name).read_text())
    put('etc/code-swarm/AGENTS.md', (source / 'config/on-box/AGENTS.md').read_text())
    put('etc/code-swarm/nftables/code-swarm-agent.nft', (source / 'config/nftables/code-swarm-agent.nft').read_text())
    put('usr/share/polkit-1/actions/com.codeswarm.agent-mode.policy', '''<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN" "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig><action id="com.codeswarm.agent-mode"><description>Configure CodeSwarm Agent Mode</description><message>Enter your local administrator password to change unattended Agent Mode, tuning, and firewall settings.</message><defaults><allow_any>no</allow_any><allow_inactive>no</allow_inactive><allow_active>auth_admin</allow_active></defaults><annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/code-swarm-agent-mode-helper</annotate></action></policyconfig>
''')
    put('usr/lib/systemd/system/code-swarm-agent-tuning.service', '''[Unit]
Description=Apply approved CodeSwarm Agent Mode CPU performance governor
ConditionPathExists=/etc/code-swarm/agent-mode
After=local-fs.target
[Service]
Type=oneshot
ExecStart=/usr/local/libexec/code-swarm-agent-mode-helper apply-boot
[Install]
WantedBy=multi-user.target
''')
    put('usr/lib/systemd/system/code-swarm-firewall.service', '''[Unit]
Description=CodeSwarm Agent Mode WAN-deny nftables firewall
Wants=network-pre.target
Before=network-pre.target
[Service]
Type=oneshot
RemainAfterExit=yes
ExecStart=/usr/sbin/nft -f /etc/code-swarm/nftables/code-swarm-agent.nft
ExecStop=/usr/sbin/nft delete table inet codeswarm_agent
[Install]
WantedBy=multi-user.target
''')
    put('etc/systemd/user/code-swarm-spaced.service', '''[Unit]
Description=Per-session virtual display manager for CodeSwarm agents
[Service]
ExecStart=/usr/local/bin/code-swarm-spaced
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
[Install]
WantedBy=default.target
''')
    put('etc/systemd/user/code-swarm-settings-admin.socket', '''[Unit]
Description=Private Settings authorization socket
PartOf=code-swarm-settings.service
[Socket]
ListenStream=%t/code-swarm-settings-admin.sock
SocketMode=0600
Accept=yes
MaxConnections=4
RemoveOnStop=yes
''')
    put('etc/systemd/user/code-swarm-settings-admin@.service', '''[Unit]
Description=Authorize one CodeSwarm Settings operation
[Service]
ExecStart=/usr/local/libexec/code-swarm-settings-admin --broker
StandardInput=socket
StandardOutput=socket
RuntimeMaxSec=630
''')
    put('etc/systemd/user/code-swarm-settings.service', '''[Unit]
Description=Per-box CodeSwarm Settings web app (loopback only)
Requires=code-swarm-settings-admin.socket
After=code-swarm-settings-admin.socket
[Service]
ExecStart=/usr/local/bin/code-swarm-settings
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
MemoryMax=128M
CPUQuota=25%
[Install]
WantedBy=default.target
''')
    put('usr/local/bin/code-swarm-desktop-setup', (source / 'product/code-swarm-desktop-setup').read_text(), 0o755)
    put('usr/local/bin/code-swarm-name', (source / 'product/code-swarm-name').read_text(), 0o755)
    put('usr/share/polkit-1/actions/com.codeswarm.name.policy', '''<?xml version="1.0" encoding="UTF-8"?>
<policyconfig><action id="com.codeswarm.name"><description>Name this computer</description><message>Approve this computer name</message><defaults><allow_any>no</allow_any><allow_inactive>no</allow_inactive><allow_active>auth_admin</allow_active></defaults><annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/code-swarm-name-helper</annotate></action></policyconfig>
''')
    for name in ('desktop.html', 'desktop.css', 'desktop.js', 'keys.mjs'):
        put('usr/share/code-swarm/desktop/' + name, (source / 'product/desktop' / name).read_text())
    for name in ('ui.css', 'lockup.svg', 'code-swarm-mark-dark.svg'):
        put('usr/share/code-swarm/desktop/' + name, (source / 'brand' / name).read_text())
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
OnUnitInactiveSec=45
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
 auth_basic "CodeSwarm OS desktop";
 auth_basic_user_file /etc/codex-remote/web.htpasswd;
 root /usr/share/novnc;
 index desktop.html;
 add_header X-Frame-Options DENY always;
 add_header X-Content-Type-Options nosniff always;
 add_header Cache-Control "no-store" always;
 location = / { return 302 /desktop/desktop.html; }
 location /desktop/ { alias /usr/share/code-swarm/desktop/; types { text/html html; text/css css; text/javascript js mjs; image/svg+xml svg; } }
 location = /settings { return 302 /settings/; }
 location /settings/ {
  if (!-f /etc/codex-remote/enabled) { return 403; }
  proxy_pass http://127.0.0.1:8766/settings/;
  proxy_set_header Host $http_host;
  proxy_connect_timeout 2s;
  proxy_read_timeout 635s;
 }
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
    put('usr/local/bin/code-swarm-mcp', (source / 'product/code-swarm-mcp').read_text(), 0o755)
    put('usr/share/code-swarm/FLEET-MCP.md', (source / 'docs/FLEET-MCP.md').read_text())
    for name in ('SKILL.md', 'agents/openai.yaml'):
        put('usr/share/code-swarm/skills/codeswarm/' + name, (source / 'skills/codeswarm' / name).read_text())
    for name in ('__init__.py', 'worker.py', 'contract.py', 'mcp.py', 'server.py', 'index.html', 'offline-inventory.html', 'static/app.js', 'static/state.js', 'static/index.html', 'static/style.css'):
        put('usr/share/code-swarm/fleet/' + name, (source / 'fleet' / name).read_text())
    put('usr/share/code-swarm/COMPUTER-NAMES.md', (source / 'docs/COMPUTER-NAMES.md').read_text())
    put('usr/share/code-swarm/UPDATES.md', (source / 'docs/UPDATES.md').read_text())
    put('usr/share/code-swarm/UPDATE-PROTOCOL.md', (source / 'docs/UPDATE-PROTOCOL.md').read_text())
    put('usr/share/code-swarm/KNOWN-CATCHES.md', (source / 'docs/KNOWN-CATCHES.md').read_text())
    put('usr/share/code-swarm/REMOTE-ACCESS.md', (source / 'product/REMOTE-ACCESS.md').read_text())


def configure(source, root):
    destination = root / 'config/includes.chroot'
    payload(source, destination)
    timers = ['code-swarm-update-download.timer']
    if (destination / 'usr/local/bin/t3').is_symlink():
        timers.append('code-swarm-t3-update.timer')
    for timer in timers:
        target = destination / 'etc/systemd/system/timers.target.wants' / timer
        target.parent.mkdir(parents=True, exist_ok=True)
        if not target.is_symlink():
            target.symlink_to('/usr/lib/systemd/system/' + timer)

if __name__ == '__main__':
    configure(Path('/work'), Path('/work/build'))

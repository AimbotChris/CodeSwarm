# Automatic private desktop (current management overlay)

Open **Home → Settings → Remote access → Private desktop setup** (also available from Connect Tailscale).
Choose a web password of at least 12 characters and approve the system prompt.
Then connect Tailscale. Setup can be done in either order. The URL appears in the
setup window when Tailscale supplies a hostname and the private services start.
The root URL redirects within the same HTTPS origin to `/desktop/desktop.html`.
On management 0.3.0, use that direct path to avoid the old internal-port redirect;
the package source for 0.3.1 fixes it.
Use the local account name shown in setup and the web password in your browser.
Your Linux login password and encrypted keyring remain separate and required.

After this one-time approval, sharing starts within roughly 20 seconds of a
Tailscale connection, including after reboot. Port 443 is reserved for this desktop;
T3 pairing continues on 8443. Enable HTTPS certificates in the tailnet if required.
The helper does not grant blanket Tailscale operator access or enable Funnel.
Conflicting Serve routes or any detected Funnel configuration stop desktop services
and require owner review. Other routes are not overwritten. Tailnet ACLs/grants
should restrict access to the owner's devices.

The browser **Paste text** panel has two actions:

- **Send to clipboard**: send text to a logged-in desktop application's clipboard,
  then paste there normally. Clipboard support depends on the remote desktop.
- **Type into field**: focus the destination field on the remote desktop, then send
  a single line as key events. This is intended for login/password fields without
  clipboard support. Control characters and line breaks are rejected so paste does
  not submit a form. Unicode keysyms are sent, but the remote application's input
  support must be tested. Review before submitting.

Text clears after sending or disconnecting and is never stored by the page. The
browser's own clipboard/history remains under your control. The internal VNC secret
is generated locally and fetched only behind web authentication, never embedded in
a URL or image. VNC and the web proxy listen on loopback only. The public-facing
connection is Tailscale HTTPS. Browser password caching follows browser behavior.

**Turn sharing off** stops desktop services and disables automatic reconnection.
The unused proxy route is retained to avoid deleting an administrator's changes.
Physical display `:0` is shared; this does not create a headless virtual display.
Boot, logout/relogin, and physical headless hardware still need qualification.

For an existing VM install the management package described in `docs/UPDATES.md`.
An already-enabled manual desktop is deliberately not migrated automatically:
review its owner/configuration, stop its services, and remove its enabled marker
before opting into the new setup. Keep a local console available during migration.

## Legacy manual configuration (without the management overlay)

# Code Swarm OS remote access

Run these steps only on the newly installed worker, after its owner approves remote access. Nothing is enrolled or enabled by the ISO. No API key is needed. Verify the physical display works first: the software shares an existing Xorg display; it does not create one. Headless boot/EDID behavior remains a per-model test.

## T3 Code

Desktop sharing and T3's coding server use different Tailscale HTTPS ports. After login, T3 listens on `http://127.0.0.1:3773/` for the local Firefox window and stops at logout. From Home, choose **Pair T3**, or run `code-swarm-t3-pair` as the desktop owner. That publishes the loopback server on port 8443 and prints a one-time link. Treat that link as a password. The desktop share below keeps port 443. Remove only the T3 route with `tailscale serve --https=8443 off`.

## Choose the first-boot access model

- **Session only:** remote access begins after local OS login. Lower privilege; somebody must log in locally after a power outage. Prepare with `sudo code-swarm-remote-setup --user "$USER" --access-model session`.
- **Authenticated login screen:** permits remote OS login after cold boot, followed by encrypted-keyring unlock. Prepare with `sudo code-swarm-remote-setup --user "$USER" --access-model greeter`. This explicitly chooses a root-owned screen-sharing service that can control the physical login screen and subsequent desktop. Protect it with tailnet ACLs plus separate web and VNC passwords. Enable it only if you accept that access model. It stays off until the activation step below.

Both modes keep normal Debian password authentication and the encrypted keyring. Neither mode automatically resumes signed-in Codex work after a power outage. Greeter mode lets an authorized operator log in remotely; fully unattended keyring unlock remains an unresolved credential-policy choice, not an enabled feature. No blank keyring or autologin is configured.

## Enroll and protect the worker

1. Run `sudo systemctl enable --now tailscaled`, then `sudo tailscale up`. Complete approval in the browser. Check `tailscale status` and review tailnet ACLs. Worker telemetry is readable by devices allowed to reach its HTTPS service. It contains resource/desktop readiness, not usernames, task contents, credentials or account tokens.
2. Set a unique VNC password. For **session mode**, as the desktop owner run `mkdir -p ~/.vnc && chmod 700 ~/.vnc`, then `tigervncpasswd ~/.vnc/passwd`. For **greeter mode**, run `sudo tigervncpasswd /etc/codex-remote/greeter.passwd` and `sudo chmod 600 /etc/codex-remote/greeter.passwd`. Choose no view-only password. Legacy VNC uses only eight effective password characters; it is never exposed outside loopback directly.
3. Set a separate strong web password with `sudo htpasswd -c /etc/codex-remote/web.htpasswd "$USER"`. For later changes omit `-c` to preserve entries. Run `sudo chown root:www-data /etc/codex-remote/web.htpasswd && sudo chmod 640 /etc/codex-remote/web.htpasswd`.
4. Create the nginx site link if absent: `sudo ln -s /etc/nginx/sites-available/codex-remote /etc/nginx/sites-enabled/codex-remote`. Check `sudo nginx -t`. Explicitly approve activation with `sudo touch /etc/codex-remote/enabled`, `sudo chmod 644 /etc/codex-remote/enabled`, then `sudo systemctl enable --now nginx codex-websockify code-swarm-status-broker`.
5. For **session mode**, run `systemctl --user start code-swarm-vnc code-swarm-status`. For **greeter mode**, run `sudo systemctl enable --now code-swarm-greeter-vnc` and `systemctl --user start code-swarm-status`. Future graphical logins start only the chosen owner's session telemetry. The broker starts before login and reports login required or display unavailable rather than claiming the app is ready.
6. Read `tailscale serve status` first. On a new worker with no existing routes, run `sudo tailscale serve --bg http://127.0.0.1:6080`. This is the port 443 desktop route. Leave a port 8443 T3 route in place. If some other route already uses port 443, stop and integrate paths deliberately. Never use Funnel. Tailscale may request explicit HTTPS enablement in its console.
7. On another authorized tailnet device open the returned HTTPS URL plus `/vnc.html`. Authenticate with the web password, then the VNC password. Greeter mode then asks for normal OS login and keyring unlock; session mode shows the already logged-in desktop. The URL plus `/code-swarm-status` should return a small read-only status report. Test a cold reboot locally before placing the worker somewhere unattended.

## Management app

On an already enrolled management computer run `python3 fleet/server.py` (installed copy: `/usr/share/code-swarm/fleet/server.py`). Open `http://127.0.0.1:8765`. Or use Home's **Open Workers management** button. It discovers peers through local `tailscale status --json`; no API key or new tailnet role is required. Put exact worker addresses in `~/.config/code-swarm/workers.json`:

```json
{
  "worker.your-tailnet.ts.net": {
    "desktop_url": "https://worker.your-tailnet.ts.net/vnc.html",
    "status_url": "https://worker.your-tailnet.ts.net/code-swarm-status"
  }
}
```

Use exactly the worker's reported hostname. The console verifies TLS, refuses redirects and unrecognized addresses, and checks report freshness. A desktop button appears only when a fresh report confirms a graphical seat plus VNC and its HTTPS route responds. HTTP401 verifies the password gate, not a successful login. Transport, desktop, ChatGPT, the T3 server process, and unknown work/sign-in are separate. A running T3 process is not a paired device or a signed-in provider. Stale or error reports clear readiness. Telemetry is advisory and may be influenced by local workloads; it never authorizes an update, access grant or drain.

The console is loopback-only and read-only. Ctrl+C stops its manual launch; Home starts an ordinary user service that can be stopped with `systemctl --user stop code-swarm-fleet`. No controller service is enabled at boot. A Mac controller needs Python3 and Tailscale installed by its owner plus the fleet folder. The offline saved-link inventory remains at `fleet/offline-inventory.html`.

## Revocation and limits

On the dedicated worker, deliberately remove its desktop Serve route and, if T3 was paired, `tailscale serve --https=8443 off`. Remove `/etc/codex-remote/enabled`, stop owner services `code-swarm-vnc code-swarm-status code-swarm-t3`, and disable/stop `code-swarm-greeter-vnc code-swarm-status-broker codex-websockify nginx`. Revoke Tailscale enrollment if desired. Preserve unrelated routes/services. This app provides no remote shell, reboot, update-install or permission-grant button.

Virtual tests proved password gates, existing-display VNC, pre-login readiness, noVNC delivery and WebSocket upgrade. Real tailnet HTTPS end-to-end enrollment and physical headless/cold-boot reliability require owner setup and actual hardware testing. Multiple graphical seats/users are not supported; the greeter mode targets LightDM display :0.

First login offers Tailscale connection and private desktop approval before tool
sign-in. Copy the desktop link from Home or Private desktop setup, open it on your
main computer while connected to Tailscale, then use **Paste text → Type into field**
for passwords. Continue checks local service state, not a successful remote login.
Skip either step to work locally; no sharing is enabled by skipping.

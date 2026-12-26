# CodeSwarm OS — Known Catches & Offline Operations Guide

Each entry lists a **Symptom**, a read-only **Check**, and a safe **Fix** that
either a human owner or an on-box agent can follow offline.

---

## 1. Tailscale 180-Day Key Expiry
- **Status:** Active operational catch
- **Symptom:** An unattended box disappears from your tailnet ~180 days after enrollment.
- **Check:**
  ```sh
  code-swarm doctor
  tailscale status --json | python3 -c "import json,sys; print(json.load(sys.stdin)['Self'].get('KeyExpiry'))"
  ```
- **Fix:** In the Tailscale admin console → Machines → choose this box → **Disable key expiry** (or tag the device via ACL tags during enrollment). `code-swarm doctor` and the Fleet console warn when fewer than 30 days remain.

## 2. Headless Display / EDID Missing (`display-unavailable`)
- **Status:** Hardware-dependent (physical thin clients)
- **Symptom:** Fleet status reports `desktop: display-unavailable` and remote desktop shows a black screen or fails to start when no monitor is plugged in.
- **Check:**
  ```sh
  loginctl show-seat seat0 -p ActiveSession --value
  for p in /sys/class/drm/card*-*/status; do echo "$p: $(cat "$p")"; done
  ```
- **Fix:** Attach an inexpensive HDMI/DisplayPort dummy EDID plug, or use per-session virtual screens (`code-swarm-space`) and T3 Code directly (neither depends on physical `:0` EDID).

## 3. Wi-Fi Adapter Missing or Soft-Blocked
- **Status:** Hardware-dependent (MediaTek MT7925, Realtek, Broadcom)
- **Symptom:** `code-swarm-network` reports no Wi-Fi adapter or disabled radio.
- **Check:**
  ```sh
  code-swarm-network --diagnostics
  dmesg | grep -iE 'firmware|iwlwifi|mt79|rtw8|brcm' | tail -n 30
  ```
- **Fix:** Toggle the physical wireless switch or run `nmcli radio wifi on`. If `dmesg` reports missing firmware or an unsupported PCI ID, check if a Debian backports kernel or newer `firmware-*` package is needed.

## 4. Playwright / Chromium Sandbox Fails to Start
- **Status:** Solved when Agent Mode is enabled
- **Symptom:** Headless Chromium or Playwright fails with `No usable sandbox` or `clone(CLONE_NEWUSER): Operation not permitted`.
- **Check:**
  ```sh
  sysctl kernel.unprivileged_userns_clone
  ```
- **Fix:** Enable **Agent Mode** (`code-swarm-agent-mode` or Settings web UI) to set `kernel.unprivileged_userns_clone=1` and raise `fs.inotify.max_user_watches=524288`. Never work around this with `--no-sandbox`.

## 5. Dev Servers / Docker Ports Exposed on WAN
- **Status:** Solved when Agent Mode firewall is active
- **Symptom:** `next dev`, `vite --host`, or `docker run -p` binds `0.0.0.0` and becomes reachable from untrusted networks.
- **Check:**
  ```sh
  sudo nft list table inet codeswarm_agent
  ```
- **Fix:** Enable **Agent Mode** so the default-deny WAN `nftables` profile is loaded. Add explicitly approved ports only as `.nft` drop-ins under `/etc/code-swarm/open-ports.d/`.

## 6. T3 Code Port (8443) vs. Private Desktop Port (443)
- **Status:** By design
- **Symptom:** `code-swarm-remote-helper` reports a route conflict on port 443.
- **Check:**
  ```sh
  tailscale serve status --json
  ```
- **Fix:** Private desktop and `/settings/` own Tailscale HTTPS port `443`. T3 Code pairing uses port `8443` (`code-swarm-t3-pair`). Never enable Tailscale Funnel on a CodeSwarm worker.

## 7. Virtual Screen Daemon (`code-swarm-spaced`) & Updates
- **Status:** Operational rule
- **Symptom:** Restarting `code-swarm-spaced` kills running browser/GUI sessions for active agents.
- **Check:**
  ```sh
  code-swarm-space list
  ```
- **Fix:** Wait for active agent screens to close (or close stale screens deliberately with `code-swarm-space close <id>`) before running package updates or restarting services.

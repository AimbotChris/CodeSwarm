# Remote-first desktop and installer branding

## Plan and implementation

1. **Name the computer.** Keep the existing friendly-name helper and logo.
2. **Get online.** Connect Wi-Fi or Ethernet using the NetworkManager picker.
3. **Connect Tailscale.** Approve on a signed-in device using the link or QR code.
4. **Open the private desktop.** Explicitly approve sharing, choose its web password,
   copy the current HTTPS link, and open it on the main computer. Use **Paste text →
   Type into field** for passwords, or **Send to clipboard** for ordinary clipboard use.
5. **Set up tools.** Open/sign into the selected tools and choose the next-login workflow.

Home opens before any provider tool. `code-swarm-workflow autostart` leaves tools
stopped until the guide is finished or its remaining steps are explicitly skipped.
Manual tool launches remain available. Finish later preserves progress and keeps
subsequent automatic tool launches deferred. Finished older guides stay finished;
unfinished older guides revisit network/desktop setup in the new order.

Continue on network/desktop steps checks current local connection/service status;
Skip remains available for local-only use. A running service does not prove the
remote browser has connected or a provider has authenticated. Links require a
fresh reconciler report and connected Tailscale; stale or unrelated URLs are hidden.

## Visual direction

Follow [DESIGN.md](../DESIGN.md) for the website palette and bracket bee.
Preserve large controls, keyboard focus and native DejaVu fonts. Python/Tk remains the desktop
foundation. The private desktop setup dialog scrolls on small displays and includes
an explicit Copy desktop link button. No new browser runtime is added to Home.

## Installation and boot

The graphical Debian installer is now the default engine. `scripts/configure-branding.py`
generates `config/includes.installer` with a CodeSwarm banner and GTK2 dark theme,
so branding starts at the language screen. This uses live-build's supported initrd
overlay mechanism, rather than changing only the ISO boot menu.

Both firmware menus offer branded installation, a dark text fallback, and recovery.
They wait for an explicit selection. The installed GRUB menu, Plymouth startup,
LightDM greeter, GTK settings, and session canvas carry the same dark identity.
Plymouth includes password/question/message callbacks; those prompts require VM
acceptance before release. The installer completion/media-removal prompt is no
longer suppressed, preventing an unattended reboot straight back into the ISO.

Debian remains the underlying installer and OS. Preserve attribution, licenses,
package names, recovery diagnostics, stock disk/password questions and explicit
write confirmation. Third-party tool interfaces retain their own branding.

## Validation and release gates

Source: 139 Python tests passed on Debian 13, three JavaScript suites passed, and
native Xvfb Home smoke passed. Normal (860×690) and compact (700×620) setup renders
use synthetic state. A cdebconf GTK render confirms the banner/theme loads, but is
not a booted installer. Theme assets generate with Debian's rsvg-convert.

Before image approval: build a fresh ISO in the marked Debian amd64 builder and
test BIOS/UEFI, language/account/disk screens, completion/ejection, installed GRUB,
Plymouth including disk-unlock prompts, LightDM password login, first-run ordering,
real Tailscale/private desktop clipboard use, and reboot persistence. Existing VM
installation, source tests and synthetic rendering do not prove those new paths.
This source change does not deploy to the existing worker or replace the old ISO.

Implementation references: [Debian Live customization](https://live-team.pages.debian.net/live-manual/html/live-manual/customizing-contents.en.html) and Debian trixie live-build `installer_debian-installer` (`includes.installer` repacking), cdebconf GTK banner paths, and rootskel-gtk theme loading. Upstream installer behavior is retained.

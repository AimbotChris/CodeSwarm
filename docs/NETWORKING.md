# Wi-Fi and Ethernet

CodeSwarm is intended for older computers as well as wired workers. Networking
comes before Tailscale in first-login setup: **Name → Get online → Tailscale →
Private desktop → Tools**. Reopen it from **Home → Settings → Wi-Fi and Ethernet**.

## Connect

Plug in Ethernet, or choose **Choose Wi-Fi or Ethernet**. The standard NetworkManager
connection list opens; use the arrow keys and Enter to select a network and enter
its password. NetworkManager handles authentication and saves the connection;
CodeSwarm never puts the Wi-Fi password in a command line, log, fixture, or image.
Use **Enable Wi-Fi** if the radio is off, and check physical wireless switches or
airplane mode if it remains blocked. Hidden networks and enterprise certificates
are configured through **Saved, hidden, or enterprise networks**. Do not disable
certificate validation to get an enterprise connection working.

Ethernet is normally preferred by NetworkManager's automatic route metrics.
Saved, autoconnect-enabled Wi-Fi may connect alongside it and carry traffic after
a cable is unplugged. This is link fallback, not a promise to detect a router or
ISP outage while Ethernet remains connected. First-time Wi-Fi requires selecting
a network and entering its credentials. CodeSwarm never auto-joins unknown open
networks, overrides administrator routing, or turns sharing on with networking.
Guest networks may require browser sign-in; a local connection is not Internet proof.

## Image coverage

The recipe explicitly includes NetworkManager, its connection editor, wpasupplicant,
iw and rfkill. Recommendations are disabled in the image, so wpasupplicant must be
an explicit input. The November 3 test ISO package manifest lacks it.

Linux supplies the drivers; firmware is separate. The image includes Intel iwlwifi,
Realtek, Qualcomm/Atheros (including ath9k USB), Broadcom brcm80211, MediaTek/Ralink,
Marvell/Libertas, TI, and ZyDAS firmware. Firmware inclusion is explicitly enabled
for both the installed system and installer media. The installer retains network
selection and password prompts and exports connections to NetworkManager.

This covers many PCI/USB adapters, not every card. Some older Broadcom devices need
b43 firmware extraction or the proprietary wl driver; some USB cards need external
modules. These are not silently installed or blacklisted globally. Use **Wi-Fi hardware
details** to view PCI/USB IDs, kernel drivers and radio blocks. Ethernet or a
Linux-supported USB adapter can provide a temporary connection when needed.

## Verification

Synthetic tests cover missing/blocked adapters, wired/wireless state, failures,
credential-free launch commands, package inclusion and setup-state migration.
Physical testing still needs a Wi-Fi-only installation, WPA2/WPA3 authentication,
hidden networks, suspend/reboot reconnect and unplugging Ethernet with saved Wi-Fi.
No real adapter compatibility or wireless authentication is established by a VM.
A new ISO is required; existing downloaded images do not acquire these changes.

References: [Debian NetworkManager package](https://packages.debian.org/trixie/net/network-manager),
[Debian firmware](https://wiki.debian.org/Firmware/), and
[NetworkManager profile settings](https://www.networkmanager.dev/docs/api/latest/nm-settings-nmcli.html).

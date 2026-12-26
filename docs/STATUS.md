# Validation status

CodeSwarm is a prototype. Passing source checks does not establish that an installer
is ready for physical machines or that a provider's authentication works.

## Current source — 2026-10-29

| Area | Evidence | Limit |
| --- | --- | --- |
| Python behavior | 109 local unit tests pass, including personal recipes, workflow, archive safety and audit tests | Synthetic fixtures; no real provider accounts |
| Fleet frontend | Both Node.js suites; T3 server process is a separate field from ChatGPT | Browser logic; not a real tailnet acceptance run. Process presence is not sign-in or active work |
| Native tool inputs | SHA256 verification and staging of the provider CLIs; T3 v0.1.4 Linux archive matches upstream SHA256SUMS | Download integrity is not runtime compatibility; the T3 binary was not executed here |
| Image configuration | Full recipe generated with synthetic legacy-vendor fixtures; final shell/Python/XML syntax checked | No packages installed into a built image |
| Tool exclusion | Full Claude-only and base-only configurations generated; omitted packages, services and native artifacts checked | Not a custom ISO build or boot |
| CLI runtimes | Codex 0.163.0, Claude Code 2.1.305 and OpenCode 1.19.3 report versions on Linux x86_64 | Not a Debian image boot or authenticated coding session |
| Desktop layout | Home and workflow chooser mapped in Xvfb with no controls clipped at their default sizes | No installed T3 or real-provider interaction |
| Public source hygiene | Working-tree and reachable-history targeted audits | No comprehensive secret-detection or security guarantee |
| Current installer | T3 runs as a user service bound to 127.0.0.1:3773 | No fresh full image build, boot, or remote pairing yet |
| Agent-guided custom images | Markdown/JSON selection validation, source packaging and selected-tool staging | Automated host launcher remains macOS-only; other-host VM provisioning is unvalidated |

Run the commands in [development setup](DEVELOPMENT.md) to reproduce source checks.
CI repeats them on GitHub; a local pass is not a claim of a successful remote run.
The workflow manifest in `config/toolchain.json` defines input selection. See the latest entry below for T3 release tracking.

## Before releasing an installer

- Complete a clean Debian amd64 build and retain package/source/toolchain manifests.
- Boot the ISO in a disposable VM; verify disk selection and cancellation leave
  unrelated disks untouched, then install to a disposable disk.
- Verify owner password, locked root, working sudo, unique hostname/machine identity,
  no copied profiles, and inactive remote access by default.
- Verify Home, ChatGPT, T3 Code, every bundled CLI, startup choices and logout cleanup.
  Confirm T3 answers on 127.0.0.1:3773 and stops at logout. Pair another device
  only after that local check.
- Verify T3 discovers the CLIs, starts a thread, and handles owner sign-in for each
  supported bundled provider. Confirm behavior when offline or unauthenticated.
- Verify desktop fit, keyboard navigation, crash recovery, and diagnostics on the
  target screen resolution.
- Test real networking, graphics, CPU support, storage, cold boot and remote access
  on each intended thin-client model. Follow [physical qualification](PHYSICAL-QUALIFICATION.md).
- Review component licenses/terms before distributing vendor binaries or an ISO.
  Publish only clean artifacts with hashes and a clear record of what was tested.

## Historical R7

The repository inherited a maintainer's record of a previous R7 image with VM
boot/install and ChatGPT launch checks. That image predates the current builder
and multi-provider changes. The ISO, screenshots and private QA logs are not in
this repository, so readers cannot reproduce those historical results from Git
alone. [R7 verification](R7-VERIFICATION.md) preserves the checksum and scope;
`docs/packages-r7.tsv` is its historical package inventory.

No physical thin-client qualification, real provider sign-in, private-image
enrollment, global job-idleness detection, or OS rollback is established here.

## Management update work (2026-11-01)

The final management overlay adds owner-approved automatic Tailscale desktop sharing,
a browser paste panel, and check/download plus explicit APT maintenance. The
`code-swarm-management` migration package and signed repository generator are in
`packaging/`; see [UPDATES.md](UPDATES.md). Production hosting/signing identity and
installed-worker desktop/OTA qualification remain outstanding. Existing manual
remote configuration stays unchanged until explicitly migrated.

Validation for this overlay: 123 Python tests passed on the dedicated Debian 13
builder, plus fleet state/UI and desktop paste JavaScript suites. The migration
`.deb` built on Debian. Actual Debian nginx/noVNC HTTP checks passed for basic
authentication, protected credential delivery, no-store headers, and module MIME
types. Synthetic release signing verified both signatures and rejected modified
metadata. No release key or endpoint was provisioned; no installed worker was
changed and no login-screen/reboot/headless acceptance is claimed.

## Computer naming (2026-11-02)

First-login naming and Home → Computer name save a persistent friendly label.
Home, connection setup and fresh configured fleet reports display it. Peer IDs,
Linux/Tailscale hostnames, routes and saved connection URLs remain unchanged; T3
labels are separate. The migration package includes the status broker and fleet
controller update. See [computer names](COMPUTER-NAMES.md).

Validation: 127 Python tests pass on the dedicated Debian 13 VM, all three Node
suites pass, and the 0.3.0 management package builds. Xvfb checks confirmed mapped,
unclipped controls for naming, Home, Connect Tailscale and private desktop setup.
Name validation, atomic persistence/failure and fleet identity/address preservation
are covered with synthetic fixtures. No installed-worker administrator approval,
real remote rename or reboot acceptance has been performed for this change.

## Latest integration evidence (2026-11-02)

This dated entry supersedes the earlier statements that no worker was changed.
An existing Debian 13 worker now has management 0.3.0 installed: checksum matched,
APT completed successfully, dpkg reported installed 0.3.0, and the download-only
timer was enabled and active. T3's private HTTPS endpoint answered HTTP 200.
After owner setup, the desktop's direct `/desktop/desktop.html` endpoint answered
HTTP 401 with its web authentication challenge. These checks do not establish
successful desktop login, keyboard/clipboard operation, provider sign-in, or
reboot/reconnection reliability.

A live test found the root desktop URL redirected to HTTP on internal port 6080.
The 0.3.1 source disables absolute nginx redirects, preserving the external HTTPS
origin with a relative Location header. The direct desktop path remains a workaround
for installed 0.3.0 workers. The 0.3.1 fix is not yet deployed to the worker.
No new ISO containing the entire latest management payload has been built.

Release-source checks for 0.3.1: all 128 Python tests passed on Debian 13 with
no skips, including a running nginx instance verifying a relative root redirect
and the protected desktop authentication challenge. All three JavaScript suites,
working-tree/history source audits and diff whitespace checks passed. The 0.3.1
Debian management package built successfully. This does not constitute a new ISO
build or deployment of 0.3.1 to the existing worker.

## Dark desktop redesign (2026-11-03)

The source now includes a T3-inspired native dark Home with large controls,
Home/Settings/Help navigation, and a four-step resumable setup guide. Naming,
workflow, Tailscale, private desktop and update windows share its lightweight Tk
theme. The BIOS/UEFI boot-menu palette is coordinated; the Debian installer itself
is still text-based, with unchanged disk and password prompts.

Validation: 133 Python tests and all three JavaScript suites passed on Debian 13.
The native Xvfb smoke check passed compact-window keyboard scrolling, setup
progression, preview isolation and session readiness signaling. The 0.4.0
management package built on Debian. Screenshot review uses synthetic state;
real sign-in, remote operation, installer boot and hardware testing remain separate.
No worker deployment or new ISO is claimed.

## Remote-first setup and full branding source (2026-11-04)

This supersedes the earlier text-installer-only design description. The guide now
orders naming, Tailscale, private desktop, then tools. Tool autostart waits for
completed/skipped setup; older unfinished progress migrates to the network step.
Private desktop links are copyable and shown only with connected Tailscale and a
fresh service report. Manual tool launch and local-only setup remain available.

The recipe enables the graphical installer, overlays its dark GTK theme and
CodeSwarm banner into both installer initrds, and adds matching boot menus,
Plymouth startup, LightDM and GTK identity. Text installation/recovery remains
available. Disk/password policy is unchanged; the completion/ejection prompt is
no longer preseeded away. See [implementation and acceptance plan](DESKTOP-REDESIGN.md).

Validation: 139 Python tests passed on Debian 13 with no skips, all three Node
suites passed, and the native Xvfb smoke passed. Synthetic native captures and a
cdebconf GTK theme render are not new ISO boot/install acceptance. The previously
installed test VM and November 3 ISO do not contain these changes. A new image,
BIOS/UEFI installation, Plymouth prompt tests, actual remote clipboard/sign-in,
and physical hardware qualification remain pending.

The 0.5.0 management package built successfully on Debian. It delivers the
remote-first desktop changes; boot/installer branding is image-only. The package
has not been installed on the existing worker or test VM.

## Wi-Fi coverage and local network setup (2026-11-05)

The recipe now explicitly includes wpasupplicant (missing from the November 3 ISO
manifest), iw/rfkill and broader Intel, Realtek, Atheros, Broadcom brcm80211,
MediaTek, Marvell, TI and ZyDAS firmware. Installer/chroot firmware inclusion is
explicit. First login adds Get online before Tailscale, with NetworkManager's
network picker, saved/hidden/enterprise editor, radio-enable action and hardware
identification. Existing finished guides stay finished; incomplete guides revisit
local networking. See [networking](NETWORKING.md) for coverage and limits.

These are source changes; no new ISO or physical Wi-Fi test is claimed. The
previous Debian/Xvfb validation predates this network step. The saved builder
credential expired, so this change has only local source/synthetic checks until
Debian builder access is restored.

Wi-Fi change validation: all 15 focused network/onboarding tests and all three
JavaScript suites passed locally. With Python 3.11 and a resolved temporary path,
the broader local run had 137 passing tests, one platform skip and one module
import failure because macOS lacks Debian's python3-apt. No Debian full-suite or
new native-window rendering pass is claimed for this change.

## Handoff and test channel — 2026-12-17

- [Compatibility, native CLI smoke and pilot gates](HANDOFF.md). The then-pinned
  v0.1.4 CLI read a synthetic project from its same-version loopback server.
  No cross-machine move on this pin. Workers shows known blockers and leaves
  unobserved activity unknown. No remote job or provider sign-in was tested.
- [Signed channel rehearsal](CHANNEL-LAB.md). A disposable Debian 13 amd64 VM
  passed migration, download-only, upgrade, rejection and interrupted-package
  recovery tests with synthetic worker fixtures. No production channel,
  live remote reconnect, installed-worker update or physical test.

## Baked enrollment bundle v2, Agent Mode, virtual screens & Settings UI (2026-12-25)

Source now includes:
- Enrollment Bundle v2 (`builder/enrollment.py`, `builder/collect.py`, ISO-root
  `builder/personalize.py` with `REVOKE.md`, installer hook `code-swarm-enrollment.sh`,
  and manifest-driven `builder/firstboot.py` with per-item claims, immediate secret
  deletion, and T3 pairing hand-back).
- Local web onboarding studio (`builder/onboard.py`, `builder/ui/`, `./setup.sh`,
  `Setup CodeSwarm.command`, `setup.bat`) and interactive external-only USB flasher.
- Opt-in owner-approved Agent Mode (`code-swarm-agent-mode`, `code-swarm-agent-mode-helper`,
  `config/nftables/code-swarm-agent.nft`, `scripts/configure-agent.py`) and on-box
  `config/on-box/AGENTS.md`.
- Unified `code-swarm` CLI (`info`, `doctor`, `doctor --share`, `guide`, `update-tools`),
  append-only `/var/lib/code-swarm/history.jsonl`, `docs/KNOWN-CATCHES.md`, and 30-day
  Tailscale key-expiry warnings in both `code-swarm doctor` and the Fleet console.
- Per-session virtual displays (`code-swarm-spaced`, `code-swarm-space`,
  `code-swarm-desktop-mcp`) and the `code-swarm-update-helper` active-screen guardrail.
- Per-box **CodeSwarm Settings** web UI (`code-swarm-settings`, `code-swarm-settings-admin`,
  `/settings/` behind existing nginx Basic Auth) and three-way config-layer update helper
  (`code-swarm-config-update`, `docs/UPDATE-PROTOCOL.md`).

### PR 3 verification

A disposable Debian 13 amd64 VM passed the Python and Node suites and native
Home smoke test. The management package built there. The generated nginx
site served Settings with Basic Auth, CSRF and a working sharing-off gate.
The user manager activated a private socket with a synthetic responder.
Separate checks exercised sudo input framing, repeated firewall loading in an
isolated network namespace, APT configuration merging, NetworkManager keyfile
decoding and a real Xvfb screenshot, drag and authenticated loopback VNC listener.

Installer tests use synthetic block inventories and debconf responses. Full ISO
builds, BIOS/UEFI installations, real-account enrollment and PAM interactions,
unattended upgrade transactions, Docker and Tailscale coexistence, physical USB
writes and hardware qualification still require separate acceptance tests.

## Shared interface language — 2026-12-25

[DESIGN.md](../DESIGN.md) supersedes the November color direction. Studio,
Settings, Workers, offline inventory and Private desktop share local CSS and
the website lockup. Native tools and boot, installer and login theme sources
use the same palette. See [UI review](DEVELOPMENT.md#ui-review).

Synthetic Chromium checks covered the web tools at 320–1160 CSS pixels.
Debian 13 source tests, the four Node suites, the Xvfb Home smoke check,
installer banner generation and the management package build were exercised
separately. No new ISO boot, installed greeter, live sign-in, worker deployment,
remote session or physical hardware qualification is implied.

## Stable T3 release tracking — 2026-12-25

New builds resolve the latest stable T3 Linux x64 archive. Managed workers
check after boot and hourly, switching the executable for the next server start.
See [T3 updates](UPDATES.md#t3-code).

The resolver selected v0.1.18. Its SHA-256 matched the GitHub asset digest and
upstream SHA256SUMS. The archive and tagged license staged successfully. A
temporary installation accepted that release and skipped a repeat download.
In a disposable Debian 13 amd64 VM the binary reported v0.1.18, served HTTP 200
on 127.0.0.1:3773, accepted a synthetic project and returned an empty thread list.
Pairing flags were checked through CLI help only.

All 206 Python tests, four Node suites, Xvfb Home smoke and management package
build passed in Debian. The staged timer and service passed systemd unit
verification with the executable path redirected to the staging directory.
Synthetic Chromium checks covered Workers, Settings and Studio at 320, 390,
768 and 1160 CSS pixels and 200% CSS zoom. No installed timer run, ISO boot,
provider authentication, real worker deployment or cross-machine move was tested.

## Fleet MCP 1.0.0 and management 0.6.0

[Setup and permissions](FLEET-MCP.md). The portable controller, worker endpoint,
companion skill and Debian payload are built from source. The Python MCP client
initialized the packaged stdio server, discovered 18 tools, read an empty fleet
and received an error for invalid input. The skill passed structural validation
and a synthetic decision exercise for ambiguous dispatch and laptop handoff.

A disposable Debian 13 amd64 VM passed 219 Python tests, four Node suites,
native Home smoke and the management package build. Synthetic Tailscale discovery
and telemetry with a certificate-verified local nginx proxy exercised Basic Auth,
worker key and CSRF checks, ranking, drain, a pending reboot request and resume.
A real Xvfb screen was created, captured and closed. Two local T3 v0.1.18
servers with separate test homes accepted synthetic launches into separate Git
worktrees. Repeated request IDs returned the original thread IDs. The provider
runs failed without configured accounts. Successful result retrieval was tested
with synthetic responses only.

No real tailnet pairing, paid provider run, cross-machine handoff, physical
deployment, live upgrade or reboot, installer build or hardware test is claimed.

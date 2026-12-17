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
The workflow manifest in `config/toolchain.json` is the source of truth for pins.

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

## Handoff and test channel — 2026-12-17

- [Compatibility, native CLI smoke and pilot gates](HANDOFF.md). The pinned
  v0.1.4 CLI read a synthetic project from its same-version loopback server.
  No cross-machine move on this pin. Workers shows known blockers and leaves
  unobserved activity unknown. No remote job or provider sign-in was tested.
- [Signed channel rehearsal](CHANNEL-LAB.md). A disposable Debian 13 amd64 VM
  passed migration, download-only, upgrade, rejection and interrupted-package
  recovery tests with synthetic worker fixtures. No production channel,
  live remote reconnect, installed-worker update or physical test.

# Agent instructions

## Start here

Read `README.md`, [DESIGN.md](DESIGN.md), `docs/DEVELOPMENT.md`, and `docs/STATUS.md`. This is a Debian image
recipe and a small Python/JavaScript desktop/fleet toolset, not an npm application.
There is no root package.json, dependency install, or development build step.

For a user's personal ISO request, follow `docs/AGENT-BUILD.md`: ask for tools,
startup choice, and optional baked enrollment choices, save their answers outside the
source tree, then validate/package with `builder/recipe.py` (and `builder/collect.py` +
`builder/personalize.py` for private personalized ISOs). There is no separate builder
app or mandatory form. Do not assume the suggested checkboxes in `BUILD-MY-ISO.md` are
confirmed selections.

## Required for every UI change

Read [DESIGN.md](DESIGN.md) before planning, implementing or reviewing any
CodeSwarm UI, including copy, setup, web tools, Home, installer and boot screens.
It supersedes older screenshots and desktop style briefs. Reuse `brand/ui.css`
and `brand/lockup.svg` on the web, `product/codeswarm_ui.py` for Tk and
`config/branding/` for system screens. Never fork a per-screen theme.
For a new pattern, update the spec, shared implementation, relevant previews
and tests together. Keep native usability, truthful status and visible
passwordless sudo disclosures. Run the [UI review](docs/DEVELOPMENT.md#ui-review)
and report visual checks and gaps in the handoff.

## Local setup and checks

Use Debian 13 or Ubuntu 24.04+ for the full suite, with system Python 3.12+,
python3-apt, python3-tk and Node.js 18+. Tests use the standard library; no pip/npm
packages or provider credentials are required. On Ubuntu, use `/usr/bin/python3`
so the distro's `apt` module is available.

```sh
/usr/bin/python3 -m unittest discover -s tests -v
node tests/test_fleet.js
node tests/test_fleet_ui.js
node tests/test_desktop.mjs
node tests/test_studio.js
python3 builder/audit-source.py
python3 builder/audit-source.py --mode history
git diff --check
```

For a local fleet preview, run `python3 fleet/server.py` and open
`http://127.0.0.1:8765`. No enrollment is required to see its missing-setup states.
For a local settings preview, run `python3 product/code-swarm-settings` and open
`http://127.0.0.1:8766`.
The installed desktop needs Xorg, Tk and systemd user services; importing its UI
scripts may start windows. Test pure policy/workflow functions with `runpy` using
a non-main run name, as the tests do. Do not execute root helpers for a smoke test.

## Where changes go

- `product/`: installed desktop tools, virtual screens (`spaced`), `code-swarm` CLI,
  per-box Settings web UI (`code-swarm-settings`), and owner-controlled setup helpers.
- `fleet/`: read-only local controller and browser UI.
- `scripts/configure.py`: main live-build recipe; calls revision overlays in order.
- `scripts/configure-workflows.py`: current toolchain and workflow image integration.
- `scripts/configure-management.py`: shared management payload for ISO and `.deb`.
- `scripts/configure-agent.py`: Agent Mode, firewall, virtual screens, and tuning overlay.
- `config/toolchain.json`, `scripts/toolchain.py`: pinned vendor inputs and staging.
- `config/installer-only/`: installer hooks (public interactive + personalized bundle preseed).
- `builder/`: isolated Mac build front end, Bundle v2 collector, ISO-root remaster, and firstboot.
- `builder/recipe.py`: portable recipe validator and source-bundle exporter.
- `update-r7/`: frozen legacy two-file patch, not the current image update system.
- `tests/`: synthetic regression fixtures, no real credentials or live APIs.

Later configure overlays can overwrite earlier files. Inspect the final generated
configuration when changing an overlay. Preserve the legacy patch's payload hashes
and fixtures unless deliberately changing that patch. Add every new image input
to `builder/source-files.txt`; repo-only contributor docs do not belong there.

## Security Model & Boundaries

CodeSwarm separates **public workstation ISOs** from **owner-personalized private agent-box ISOs**:

### Public ISOs & Repo Hygiene (Strict, Non-Negotiable)
- Run image builds only in a fresh, dedicated Debian amd64 VM with the required
  builder marker. `builder/guest-build.sh` and image configuration use `/work` and
  perform root package/system changes. Never run them on the developer's host.
- Public ISOs must remain 100% credential-free, interactive for disk and account setup,
  and inactive for remote access until the owner enables it (`0990-clean-identity`).
- Never read or copy real live account profiles (e.g., host `~/.codex/auth.json`) into
  fixtures, public images, or git. Do not commit credentials, auth links, vendor binaries,
  ISOs, caches, logs, private evidence, or machine identity. Use clearly synthetic fixtures.
- Run `builder/audit-source.py` (working + `--mode history`) before public release.

### Personalized Agent-Box ISOs & Unattended Operation (Opt-In, Owner-Approved)
- **Baked enrollment bundles (Bundle v2):** Private personalized ISOs may carry a
  per-box `/code-swarm-enrollment.tar` outside the squashfs (assembled via `builder/collect.py`
  and `builder/personalize.py`), containing individually revocable credentials (Wi-Fi,
  Tailscale auth/OAuth, Claude setup-token/API, Codex API or throwaway-minted auth,
  OpenCode, per-box GitHub SSH/PAT, optional `web.htpasswd`, and `identity.json`). Every
  private ISO must emit `REVOKE.md` and delete consumed bundle secrets on first boot.
- **Unattended single-disk install & account preseed (personalized ISOs only):**
  Personalized bundles may preseed `passwd/username` + `passwd/user-password-crypted`
  from `identity.json`, and may opt into single-internal-disk unattended installation
  (`unattended_single_disk: true`). Unattended partitioning MUST fail closed to
  interactive selection whenever `count(non-USB internal disks) != 1`.
- **USB flashing (`builder/mac.py flash-usb`):** Must list only external physical
  removable disks and require explicit confirmation of the exact disk identifier
  before writing. Never auto-select a host disk.
- **Unattended Agent Mode:** Opt-in (via bundle or owner approval). Disables sleep,
  sets performance governor, enables `kernel.panic` auto-reboot, enables `loginctl`
  linger + boot-time `code-swarm-t3`/`code-swarm-settings`/`code-swarm-spaced`,
  enables passwordless `sudo` for the owner account (`/etc/sudoers.d/20-code-swarm-agent`,
  validated with `visudo -cf`, for autonomous agent package/service work),
  enables the WAN-deny `nftables` firewall, raises inotify/userns limits, and enables
  Debian **security-only** unattended patches (no automatic reboot, `--no-remove`).
- **Remote administration via Settings web UI:** Exposed only on loopback/Tailscale
  HTTPS behind `web.htpasswd` + CSRF. Privileged actions (Agent Mode, computer name,
  explicit APT install, hash-verified tool updates) run via the narrow
  `code-swarm-settings-admin` helper (using `sudo -S -k` password auth in workstation
  mode, or `sudo -n` when Agent Mode passwordless sudo is active).

### Non-Negotiable Core Guardrails (Always Enforced)
- Keep services loopback-only until explicitly published over Tailscale HTTPS; forbid
  Tailscale Funnel and permissive TLS (`verify=False`).
- Keep local root login locked (`passwd -l root`) and public workstation ISOs
  password-authenticated by default (passwordless `sudo` is opt-in via Agent Mode or
  personalized bundle `passwordless_sudo: true`).
- Never use `--no-sandbox` for browsers; use `kernel.unprivileged_userns_clone=1`.
- Keep `code-swarm-desktop-mcp` scoped strictly to virtual displays (`code-swarm-space`),
  refusing physical `:0` by default.
- Keep tool installs and updates checksum-verified (SHA-256); never blindly curl-pipe `latest`.
- Keep telemetry truthful: never infer login, readiness, or idleness for unobserved providers.
- Do not change repository visibility or flash physical disks without explicit user confirmation.

Update documentation with behavior changes. Separate source tests, native binary
smoke checks, VM boot tests, real authentication, and physical hardware results.
Do not call an image verified because unit tests pass. CodeSwarm's original source
is GPL-3.0-only; preserve upstream licenses and document third-party additions.

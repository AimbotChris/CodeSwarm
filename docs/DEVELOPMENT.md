# Development setup

Use Debian 13 or Ubuntu 24.04+ for the full test suite. You need Git, system Python
3.12+, Python's Tk and APT bindings, and Node.js 18+. The fleet server itself needs
only Python 3.10+ and its standard library. There are no pip or npm dependencies
for the repository's tests or server.

On a development Debian/Ubuntu machine, install test prerequisites:

```sh
sudo apt update
sudo apt install git python3 python3-apt python3-tk nodejs
git clone https://github.com/AimbotChris/CodeSwarm.git
cd CodeSwarm
```

Run the same source tests as CI:

```sh
/usr/bin/python3 -m unittest discover -s tests -v
node tests/test_fleet.js
node tests/test_fleet_ui.js
node tests/test_studio.js
node tests/test_desktop.mjs
python3 builder/audit-source.py
git diff --check
```

Use the distro Python for `python3-apt`; an unrelated Python or isolated virtual
environment may not see it. Tests use temporary directories and synthetic fixtures,
not live accounts, system services, disks, or paid API requests. The optional
`tests/private_remaster_smoke.py` is separate: it needs image tools and a disposable
root environment. It is not part of ordinary unit-test discovery.

## Run individual components

```sh
python3 fleet/server.py
# Open http://127.0.0.1:8765; Ctrl+C stops it.

python3 -m unittest discover -s tests -p test_workflows.py -v
python3 product/code-swarm-workflow get-default
```

Without Tailscale, the fleet console shows setup guidance. For actual peers and
desktop links, follow [remote access](../product/REMOTE-ACCESS.md). UI scripts need
a graphical display; the installed session also needs Debian's systemd user manager.
Do not execute system configuration or root helpers on your development host.

## Image recipe

`scripts/configure.py` generates live-build configuration under `/work/build` in
a dedicated Debian amd64 build VM. It reads `scripts/add-remote.py`, then the
R5/R6/R7 overlays, then `scripts/configure-workflows.py`. Later overlays win.
`builder/configure-firstboot.py` adds the dormant optional enrollment service.
`builder/guest-build.sh` installs build dependencies, fetches checksum-verified inputs,
generates configuration, builds the ISO, and exports manifests.

The existing [Mac build front end](MAC-BUILDER.md) provisions that isolated VM.
There is no supported standalone Linux launcher yet. The [agent build runbook](AGENT-BUILD.md)
describes equivalent VM provisioning on other hosts. Do not run the guest script
on the host or treat source tests as an ISO build. The entire image path is still
awaiting fresh acceptance testing; see [status](STATUS.md).

## Updating tool inputs

T3 follows the latest stable GitHub release. `product/codeswarm_t3.py` validates
the release tag, official Linux x64 asset URL and SHA-256 digest. Fetch saves the
resolved release in `vendor/t3-release.json` after verification. Stage uses that
same release offline and checks the bytes again. A missing digest, unexpected
layout or changed tagged license stops the build. Review any upstream changes
before changing the resolver or the notice hash. Run the [T3 smoke test](HANDOFF.md)
against the exact resolved archive.

For pinned provider CLIs, review the upstream release, license, supported architecture, runtime requirements,
and T3 provider compatibility. Update `config/toolchain.json` with an exact version,
immutable version URL, and SHA256 from upstream. Claude's native npm artifact was
checked against registry SHA512 integrity before recording its SHA256. Do not use
`latest` URLs or accept a new hash just because a download changed.

In an isolated workspace, `python3 scripts/toolchain.py fetch --cache /path/to/cache`
fetches and verifies the reviewed inputs. They are ignored under `vendor/`.
`python3 scripts/toolchain.py stage --build /path/to/fresh-stage` verifies them again
and creates a staging tree, without installing anything on the host. The build
chroot checks CLI versions and records the results. A full acceptance run must also
launch T3 and test provider discovery and owner authentication.

Add new image source files to `builder/source-files.txt`. Keep repo-only docs outside
that allowlist. Before publication, run `python3 builder/audit-source.py --mode history`
as well as the default working-tree check. To audit an exact Git index, use
`python3 builder/audit-source.py --mode index` after staging the intended files.

`builder/recipe.py check --recipe /path/to/recipe.json` validates a personal build.
Its `bundle` action exports allowlisted source with the validated selection and
hash manifest. No app, GUI or platform-specific Python dependency is required.
The image build filters vendor downloads, package staging, CLI smoke checks and
startup defaults from that selection. Recipes cannot contain shell commands or URLs.

## Management package checks

Run `node tests/test_desktop.mjs` in addition to the fleet JavaScript suites.
`tests/test_management.py` covers remote route ownership, disconnect behavior,
package staging, and maintenance boundaries. `scripts/configure-management.py`
runs last and shares its payload generator with `packaging/build-deb.py`.
The package is built on Debian without running the live-image configuration.
See [UPDATES.md](UPDATES.md) for migration and signed repository generation.

## Native desktop smoke check

With Xvfb installed on Debian, run `xvfb-run -a /usr/bin/python3 tests/home_ui_smoke.py`.
This exercises compact-window keyboard navigation, setup progression, safe preview
mode, and the session readiness marker without launching provider or privileged
setup tools. It does not test actual authentication or remote connectivity.

The live-build recipe uses `--build-with-chroot true`. Debian 13 live-build
prepares a separate installer chroot for DNS setup and offline package indexes;
disabling it breaks the installer stage on current trixie live-build. This chroot
still runs only inside the dedicated builder VM.

## Handoff and signed channel labs

See [native T3 smoke and synthetic Workers preview](HANDOFF.md) and
[disposable APT rehearsal](CHANNEL-LAB.md). The latter is deliberately outside
unit discovery and must only run inside a fresh, snapshotted lab VM.

## UI review

Read [DESIGN.md](../DESIGN.md) before changing any owned interface. Start with
[shared web controls](../brand/ui.css) or [the native theme](../product/codeswarm_ui.py).
Local styles describe layout. Put shared controls, state colors and type rules in
the common source. Keep the design panel examples in `.impeccable/design.json`
aligned. If a new image asset is needed, update the source allowlist, static
handlers and management package. Preserve same-origin policies and the authenticated
desktop path. No special build step is needed.

1. Run `python3 -m unittest discover -s tests -p test_design.py -v` and all four
   Node suites. The design tests run in ordinary CI discovery. They check the
   palette, contrast, shared assets served on loopback, package staging, local
   color overrides, brand references and Agent Mode disclosures.
2. Inspect Studio, Settings and Workers together at the same zoom using
   synthetic data. Use `python3 tests/preview_fleet.py` for Workers. It uses
   port 8766, also the default Settings port, so stop one before starting
   the other. For browser captures of Studio and Settings intercept
   `/api/inspect` and `/settings/api/state` (or `/api/state` locally) with
   synthetic fixtures before navigation. Block write requests. Never capture
   real host defaults, SSH keys, tokens, private URLs or provider data.
3. Check 1160, 768, 390 and 320 CSS pixels, 200% zoom and keyboard alone.
   Compare the same header, buttons, labels and fields. Check long names,
   wrap, focus, current step, tabs, selection, disabled and loading controls,
   unsupported processor, empty search, stale reports and errors. Check that
   passwordless sudo is visible before opting in. Never trigger a real build,
   enrollment, disk write or admin action for visual review.
4. For native changes run the Xvfb smoke check above. Inspect Home, setup,
   Settings and Help at 860 × 690 and 700 × 620. Verify keyboard traversal,
   focus reveal, copy and resume. Review generated branding separately.
   List the screens and states tested in the PR, plus any unverified native,
   boot, authentication or hardware behavior. Keep captures out of Git.

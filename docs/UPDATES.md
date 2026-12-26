# Updates without reinstalling

CodeSwarm uses Debian APT packages for in-place maintenance. The first management
package migrates an existing Debian 13 CodeSwarm installation; subsequent versions
use the same package name. No ISO or new VM is needed for these management updates.

## What is implemented

- `code-swarm-management`: private desktop setup, browser paste controls, connection
  timer, Home/Connect controls, and explicit update UI.
- Existing image-owned files are backed up once under
  `/var/backups/code-swarm-management/initial` before dpkg takes ownership.
- Remote access stays off until the installed owner approves it. Existing manual
  sharing is not silently migrated. Its original nginx configuration is retained.
- The daily APT timer checks and downloads packages only. The separate T3 timer
  prepares new stable releases. Neither timer reboots the computer.
- Home → **Check and install updates** opens normal, authenticated APT maintenance.
  Installation requires an explicit maintenance acknowledgement and APT confirmation.
  Packages can restart services: save work and stop jobs first, preferably with a
  local console available. There is no reliable all-provider idle detector.
- APT retains Debian and existing vendor repositories. Provider CLI upgrades
  still require separate review.

## T3 Code

New images resolve the latest stable Linux x64 server when fetching build inputs.
The image and management package enable `code-swarm-t3-update.timer` for managed
T3 installations. It checks shortly after boot and hourly with up to two minutes
of jitter. A computer built without T3 stays without it.

The updater checks the official GitHub release asset SHA-256 and the tagged
license against the reviewed notice hash. It extracts the full archive and
atomically switches `/usr/local/bin/t3`. Missing metadata, a changed license,
checksum failure or an older release leaves the installed version in place.
It keeps the image tree, previous release and running server trees. The timer
never restarts a session. Save work and check active jobs before intentionally
restarting the user service. A newer CLI on disk can coexist with an older
running server.

- Inspect the version selected for the next launch with `code-swarm update-tools status`.
- Check now with `sudo systemctl start code-swarm-t3-update.service` and inspect
  `journalctl -u code-swarm-t3-update.service`.
- Pause checks with `sudo systemctl disable --now code-swarm-t3-update.timer`.
  Resume with `sudo systemctl enable --now code-swarm-t3-update.timer`.

The original build record stays in `/usr/share/code-swarm/toolchain.json`.
Verify actual client and server compatibility before a [handoff](HANDOFF.md).

## Build the migration package

Run in Debian, not on the developer Mac. This packages files; it does not run the
image builder or install anything:

```sh
python3 packaging/build-deb.py --version 0.3.1 --output /tmp/code-swarm-management_0.3.1_all.deb
```

For portable inspection without dpkg, use `--stage-only --output /tmp/new-stage`.
The output directory must not exist. Only explicit source files enter the package;
no profiles, passwords, vendor binaries, projects, or machine identity are included.

Transfer the reviewed package to the existing worker and install once:

```sh
sudo apt install ./code-swarm-management_0.3.1_all.deb
```

This requires the existing CodeSwarm greeter VNC service and Debian 13. Existing
configuration prompts must be reviewed, not automatically answered. Open **Private
desktop setup** once after installation. A manually enabled legacy desktop must be
reviewed and disabled before switching; the helper refuses to silently replace it.

## Signed release channel

A production HTTPS host and release signing identity have not been selected. Until
those are provisioned and installed on workers, **CodeSwarm OTA is not active**.
Debian's configured repositories can still be maintained normally.

Create each repository snapshot in a new directory on a Debian release machine
with `apt-utils` and GnuPG. Supply a pre-existing release key's full fingerprint:

```sh
python3 packaging/publish-repository.py --key FULL_RELEASE_KEY_FINGERPRINT \
  --output /tmp/codeswarm-repository /tmp/code-swarm-management_0.3.1_all.deb
```

The tool produces Packages, Release, InRelease, Release.gpg, and the public key.
Metadata expires after 14 days; publish a fresh signed snapshot before expiry even
if no package changed. Upload the completed snapshot atomically to the chosen HTTPS
host. Keep older referenced pool files available while clients update. Never upload
private signing keys. Test each release on a disposable worker before promotion.

Bootstrap trust once: verify the public key's full fingerprint through an independent
trusted channel, install it under `/etc/apt/keyrings/codeswarm.gpg` (root-owned,
mode 0644), then create `/etc/apt/sources.list.d/codeswarm.sources`:

```text
Types: deb
URIs: https://YOUR-RELEASE-HOST/codeswarm
Suites: stable
Components: main
Architectures: amd64
Signed-By: /etc/apt/keyrings/codeswarm.gpg
```

`YOUR-RELEASE-HOST` is deliberately a placeholder, not a working release endpoint.
Do not use `trusted=yes`, skip signature checks, or copy a private signing key to
workers. Publish the key fingerprint separately from the repository itself.

## Recovery and boundaries

APT updates are not atomic OS updates. Keep VM snapshots or tested backups before
maintenance. The migration backup is a file recovery aid, not automatic rollback
for package scripts, kernels, or databases. A previous `.deb` may help roll back
management code, but migrations must be explicitly designed to support it.

Major Debian upgrades, A/B boot partitions, automatic rollback, signed provider-tool
packages, and fleet-wide rollout rings are future work. A new ISO remains useful for
installation and disaster recovery, not ordinary updates.

Stop automatic downloads with:

```sh
sudo systemctl disable --now code-swarm-update-download.timer
```

## Verification

Source tests cover route conflicts, private-only defaults, disconnect behavior,
payload contents, maintenance commands, and Unicode/control-character mapping.
VM boot/reconnect, greeter clipboard typing, real browser authentication, and a
production signing/hosting trust chain require separate qualification. Unit tests
are not evidence that those live flows passed.

The management payload also includes **Home → Settings → Computer name** and first-login
naming. Names survive package upgrades; network addresses stay unchanged. See
[computer names](COMPUTER-NAMES.md) for visibility and migration details.

Repository checks use APT's strict error mode. A failed refresh stops the
scheduled command before download even when old lists exist. This does not
invalidate cached packages or prevent separate manual APT operations. Always
complete a successful check before approving maintenance. See the repository's
`docs/CHANNEL-LAB.md` for the disposable rehearsal and release responsibilities.

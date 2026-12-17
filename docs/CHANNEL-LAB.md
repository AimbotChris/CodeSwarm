# Disposable signed update rehearsal

Run only on a new throwaway guest. The test writes synthetic system files,
installs packages, enables the download timer and deliberately interrupts dpkg.
Never run on an installed worker, on the Mac, or in the image builder.
No ISO, Tailscale enrollment, vendor keys or provider credentials are needed.

## Repeat from a clean checkout

The following commands use Lima on macOS and the pinned Debian 13 amd64
cloud base. Pick a fresh name with the `cs-proof-` prefix. No mounts or agent
forwarding. The source transfer uses committed bytes only.

```sh
set -eu
vm=cs-proof-lab
limactl start --tty=false --name="$vm" builder/lima.yaml
limactl shell --workdir=/ "$vm" bash -ec '
  sudo apt-get update --error-on=any
  sudo env DEBIAN_FRONTEND=noninteractive apt-get install -y --no-install-recommends \
    python3-apt python3-tk git xvfb xauth apt-utils gnupg openssl nginx-light \
    apache2-utils python3-qrcode xterm pkexec polkitd tigervnc-scraping-server \
    tigervnc-tools novnc websockify nodejs curl'
limactl stop "$vm"
limactl snapshot create "$vm" --tag clean
limactl start --tty=false "$vm"
git archive HEAD | limactl shell --workdir=/ "$vm" bash -ec 'mkdir -p ~/source; tar -xf - -C ~/source'
limactl shell --workdir=/ "$vm" bash -ec '
  cd ~/source
  sudo touch /run/cs-lab-snapshot-confirmed
  python3 tests/rehearse_channel.py'
```

Stop the lab with `limactl stop "$vm"`. To retry, apply
`limactl snapshot apply "$vm" --tag clean` while stopped, then repeat from
the second start. Delete only this disposable instance when finished.

## Evidence and limits

On Debian 13.7 amd64 with APT 3.0.4, the rehearsal used the shared management
payload and publisher, one-day disposable Ed25519 keys and nginx on loopback
HTTPS. Only public snapshots were served. The signing directory was discarded
before the install phase. The TLS certificate was trusted only for this endpoint
and the public signing key only through the test source's Signed-By field.
No global trust changes. The VM snapshot was restored between rehearsal attempts.

| Check | Observed |
| --- | --- |
| Modified InRelease, unrelated public key, correctly signed expired InRelease | Each refresh failed with the expected cause |
| Initial install of 0.3.1~lab1 | Migration backup matched the synthetic original |
| Tamper after a good refresh | Strict check failed with previously cached metadata |
| Download of 0.3.2~lab1 | Archive present, 0.3.1~lab1 still installed |
| Ordinary APT upgrade | 0.3.2~lab1 installed |
| Signed bad 0.3.3~lab1 terminating its own postinst | APT failed and dpkg reported half-configured |
| Corrected 0.3.4~lab1 | APT recovered and dpkg audit was clean |

The checks compare synthetic account, project, T3 settings, owner, computer name,
greeter and nginx files, plus guest identity and user database digests. They
also check the original backup, delivered controller and updater bytes, and
enabled/active download timer. The previous packages remain in the lab pool.
The greeter is a marker and a dummy package provides the Tailscale dependency.
The lab deliberately keeps its synthetic local conffile and preapproves only
test APT commands. Never use those options as worker policy.

This tests a failed configuration script and forward recovery. It does not
test loss of power during unpack, downgrade, OS rollback, real authentication,
live sessions, a private reconnect, a new job or physical hardware.

## Release responsibilities before any promotion

- **Release maintainer** builds reviewed management packages on Debian. Keep
  offline release credentials off workers. Sign fresh metadata at least weekly
  for the 14-day lifetime. Monitor expiry and alert before the next refresh is
  missed. Verify signatures, hashes, package contents and the lab run.
- **Repository operator** publishes complete snapshots via a single atomic switch
  on HTTPS. Stage only public files with web-readable permissions. Keep all
  referenced package paths immutable through the last referencing metadata's
  lifetime plus a client retry window. Retain known-good packages privately
  for supported downgrades. Remove defective versions from new indexes.
- **Signing custodian and worker owner** verify new fingerprints independently,
  deploy an overlapping repository-scoped public keyring via the old trusted
  channel, verify adoption before switching signers, and retire the old key
  after old snapshots expire. On compromise stop promotion and re-bootstrap
  trust independently. Never rely on a compromised signer for replacement.
- **Worker owner** uses a manual window. Hold new work across all entry points,
  save sessions and confirm direct agents are stopped. Recheck jobs, pending
  reboots and package changes immediately before explicit local approval.
  Defer if activity remains unknown. Separately approve restarts and reboots.
  Verify local recovery, services, private reconnect and a test job before
  removing holds. The current controller cannot enforce these steps.
- **Fleet owner** gates progression from disposable VM to one specifically
  approved worker, then wider rollout only after that worker passes. No
  production channel is configured by this rehearsal.

Keep Debian and Tailscale on their normal signed channels. For T3 and providers,
review upstream licenses and redistribution first, pin immutable versions and
checksums, then test with synthetic settings and sessions and an approved
authenticated canary before promotion. Management updates leave these binaries
alone. Use the ISO for installation or recovery. Major distro upgrades and
bootable rollback remain separate work.

# Security

CodeSwarm is a prototype without a security support SLA or a production-hardened
release. Keep it on machines and networks you control, with current host software
and deliberate access permissions.

For sensitive reports, use the repository's **Security → Report a vulnerability**
option if it is available. If it is unavailable, open an issue requesting a private
contact route without describing the vulnerability or including sensitive data.
Never post credentials, live authorization URLs, private ISOs, or authenticated logs.

Useful reports include the affected commit, expected and observed behavior, and
minimal reproduction steps using synthetic data. Identify whether the problem is
in CodeSwarm source or an upstream component; report upstream issues to that vendor
as well. No response time or fix date is promised.

## Security Model

- **Public ISOs** contain no credentials, do not enroll workers or publish remote
  access by default, and require interactive disk and account setup.
- **Personalized Private ISOs** (optional, built via `builder/collect.py` and
  `builder/personalize.py`) map a per-box `/code-swarm-enrollment.tar` outside the
  squashfs. Treat the private ISO, written USB stick, builder VM, snapshots, and
  backups as credentials. Every baked credential is per-box and individually revocable;
  follow the generated `REVOKE.md` to revoke exposed credentials and review enrolled
  devices. Deleting files alone does not revoke access.
- **Unattended installation** on personalized ISOs is strictly opt-in and fails closed
  to interactive partitioning unless exactly one fixed internal disk is detected twice
  at partitioning time. Additional disks, unknown transports and removable media
  require manual selection. The collector checks the effective identity after
  combining file and CLI options. Any unattended erase requires explicit confirmation.
- **Remote access & Settings web UI** bind loopback-only and are published exclusively
  over private Tailscale HTTPS (Tailscale Funnel is rejected) behind HTTP Basic Auth
  and CSRF protection. The HTTP unit retains NoNewPrivileges. An owner-only
  socket activates a separate broker for one command. Sudo checks the owner
  password without using cached authorization, or runs non-interactively
  when the owner has enabled passwordless sudo. The four-action dispatcher
  receives JSON on a separate socket. Disabling sharing gates the Settings proxy.
- **Host privilege & isolation:** Root login stays locked (`passwd -l root`). Public
  workstation ISOs keep `sudo` password-authenticated by default; opt-in Agent Mode (or
  personalized bundle `passwordless_sudo: true`) installs `/etc/sudoers.d/20-code-swarm-agent`
  after visudo validation. Agent Mode requires a verified loaded firewall before
  granting this privilege. A standalone bundle grant changes sudo policy only.
  Disabling Agent Mode revokes the shared grant. Virtual screens require
  per-space Xauthority and a managed display. Loopback VNC requires a separate
  per-space password file.
- **Updates & telemetry:** Opt-in Agent Mode enables Debian security-only unattended
  updates (without auto-reboot or package removals); full upgrades and hash-verified CLI
  tool updates require explicit owner confirmation. Fleet telemetry is advisory and
  never infers account sign-in or job idleness.

Before distributing an installer, review all component licenses and terms and run
the validation checklist in [docs/STATUS.md](docs/STATUS.md). The source audit is a
targeted credential/artifact check, not a comprehensive security assessment.

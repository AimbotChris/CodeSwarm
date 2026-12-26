# CodeSwarm OS

A lightweight Debian coding workstation for x86_64 thin clients.

CodeSwarm brings your coding tools into one simple desktop. First login guides you through naming, Wi-Fi or Ethernet, Tailscale, and private desktop access
before tool sign-in. T3 Code is the default workflow after setup. Codex CLI, Claude Code, OpenCode, ChatGPT, Git, and a terminal are also
available. Choose what opens at login from **Home → Open tools**. Sign in with your
own provider accounts. T3 Code runs their work on this computer, and you can pair
another device to it after Tailscale enrollment.

**Status: prototype.** This repository contains source and image-building recipes,
not a supported OS release or a downloadable installer. The latest source still needs a fresh full-image acceptance run and hardware
qualification. An earlier private T3 image and the management package have been
exercised on a user VM; that is not a validated public image release.
See [validation status](docs/STATUS.md) for what has actually been tested.

## Coordinate computers from your agent

[Install the CodeSwarm fleet MCP and companion skill](docs/FLEET-MCP.md).
Compare worker capacity, dispatch new T3 tasks into separate worktrees, collect
results, inspect isolated screens and request maintenance. Worker control is
off until the owner grants it. The browser console remains read-only.

## Make your own ISO

### Option 1: One-click CodeSwarm Studio (recommended)

Clone or download this repo, then:
- **macOS:** double-click **`Setup CodeSwarm.command`** (or run `./setup.sh`)
- **Linux:** run **`./setup.sh`**
- **Windows:** double-click **`setup.bat`**

This opens a guided 5-step web studio at `http://127.0.0.1:8767` to inspect your
machine, pick tools & Agent Mode, bake per-box revocable credentials into an
Enrollment Bundle v2 (`REVOKE.md` included), and review the effective install policy.

Choose the **Target processor** in Step 1. A Mac with Apple Silicon can build
an amd64 installer for an Intel or AMD PC. Debian supports ARM64, but CodeSwarm
does not yet ship an ARM64 kernel, boot image or pinned toolchain. Studio blocks
that combination before creating credentials.

Agent Mode defaults off and includes passwordless sudo when selected. Building
and personalizing an ISO requires macOS with Lima and QEMU. Flashing requires
a removable external USB drive and terminal confirmation of its exact disk ID.

### Option 2: Paste this into your coding agent of choice

> Help me build my own CodeSwarm ISO locally. Get the source from
> https://github.com/AimbotChris/CodeSwarm and read AGENTS.md and docs/AGENT-BUILD.md.
> Ask which coding tools I want and what should open when I log in. Explain the
> options simply; inspect my computer yourself rather than asking me technical
> setup questions. Save my choices, check the prerequisites, and build in an
> isolated local Debian VM. Keep accounts and credentials out of the image.
> Do not upload the ISO or write it to a USB or physical disk. When finished,
> give me its local location, verified checksum, and a clear test-status summary.

Your agent asks the questions and handles the build; there is no extra app or form
to fill out. You need an agent with local computer access. The output is a Debian
installer for an x86_64 PC, regardless of the starting computer. macOS has an
automated launcher; Windows/Linux require agent-operated VM setup and are not yet
validated end to end. Builds need substantial free disk space and can take hours.
CodeSwarm does not host installer images.

## What is included

- Debian 13 amd64 with a small Openbox/Xorg desktop and local recovery controls.
- ChatGPT and T3 Code, plus native Codex, Claude Code, and OpenCode CLIs.
  T3 Code follows the latest stable release. [Verified updates](docs/UPDATES.md#t3-code)
  take effect on the next server start. T3 serves this computer on `127.0.0.1:3773`. Pairing uses Tailscale port 8443 so desktop sharing can keep port 443.
- Git, SSH client, ripgrep, build tools, and Debian Node.js/npm.
- A personal startup choice: any bundled workflow, a terminal, or Home only.
- Optional Tailscale connectivity and a local, read-only worker console.

Provider accounts, subscriptions, and repository access are set up by each user.
ChatGPT desktop and Codex CLI sign-in are separate. Other providers can be added
using their official installers and T3's provider settings.

## Try the source

```sh
git clone https://github.com/AimbotChris/CodeSwarm.git
cd CodeSwarm
python3 fleet/server.py
```

Open [127.0.0.1:8765](http://127.0.0.1:8765). The console uses Python's standard
library. Live discovery requires an installed, connected Tailscale client;
without it, the console shows setup guidance. This command does not install the OS.

For development dependencies and tests, see [development setup](docs/DEVELOPMENT.md).
Agents should start with [AGENTS.md](AGENTS.md). All interfaces follow the
[CodeSwarm design language](DESIGN.md).

## Build or use the OS

The existing build front end runs a dedicated Debian VM through Lima on macOS.
The OS and image recipe are Linux-based; the Mac front end is optional tooling,
not the product. A standalone Linux build launcher is not provided yet.

- [Build an installer](docs/MAC-BUILDER.md)
- [Choose tools and sign in](docs/WORKFLOWS.md)
- [Installation and recovery](docs/R7-INSTALL-AND-UPDATE.md)
- [Optional remote access](product/REMOTE-ACCESS.md)
- [Physical hardware checklist](docs/PHYSICAL-QUALIFICATION.md)

Installation requires explicit disk selection and confirmation. No script here
automatically flashes a physical disk. Optional private enrollment images contain
credentials and must never be published.

## Current limits

Crash recovery detects process exits, not hangs or idle work. Fleet status shows
the ChatGPT process and the T3 server process separately, and neither one means
the account is signed in or a job is active. Global job
draining, unattended provider sign-in, and OS rollback are not implemented.
Pinned third-party tools need separate update review. Linux Computer Use is not
claimed. Hardware and headless operation still require testing on each model.

## Contributing and licensing

Read [CONTRIBUTING.md](CONTRIBUTING.md) for changes and validation, and
[SECURITY.md](SECURITY.md) for reporting security issues.

CodeSwarm's original source is licensed under [GPL-3.0-only](LICENSE).
Third-party software retains its own licenses and terms, including proprietary
applications downloaded by the build. See [THIRD-PARTY.md](THIRD-PARTY.md) before
distributing an image. CodeSwarm is an independent project, not an official OpenAI,
Anthropic, Debian, T3, or Tailscale distribution.

### Private desktop and in-place updates

The current source provides **Private desktop setup** under Home → Settings → Remote access and Connect Tailscale, plus a per-box **CodeSwarm Settings** web UI (`/settings/` behind the same Tailscale HTTPS + web password gate), **Agent Mode** (opt-in sleep off, performance governor, panic auto-reboot, boot linger, and WAN-deny `nftables` firewall), per-session virtual screens (`code-swarm-space` / `code-swarm-spaced` + `code-swarm-desktop-mcp`), `code-swarm doctor`/`info`/`guide`, and **Enrollment Bundle v2** (`builder/collect.py` + ISO-root `builder/personalize.py` with `REVOKE.md`).
Once approved by the owner, remote access reconnects over private Tailscale HTTPS after boot
and provides explicit clipboard and password-field paste controls. See
[remote setup](product/REMOTE-ACCESS.md), [known catches](docs/KNOWN-CATCHES.md), [update protocol](docs/UPDATE-PROTOCOL.md), and the [package/OTA path](docs/UPDATES.md).
The migration package avoids rebuilding an existing VM; a production signed
CodeSwarm repository is not yet provisioned.

### Computer names

Choose a readable name at first login or from **Home → Settings → Computer name**. CodeSwarm
shows it in Home, connection setup, and configured Workers while preserving saved
connection addresses. See [computer names](docs/COMPUTER-NAMES.md).

For agents updating the project website, use the evidence-bounded
[website handoff](docs/WEBSITE-AGENT-HANDOFF.md).

Wi-Fi setup and hardware coverage: [networking](docs/NETWORKING.md).

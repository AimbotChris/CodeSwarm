# Website update handoff — CodeSwarm OS

Prepared 2026-11-02. This document describes the source shipped with this commit.
Before writing copy, read this file and `README.md`, `docs/STATUS.md`,
`docs/WORKFLOWS.md`, `product/REMOTE-ACCESS.md`, `docs/COMPUTER-NAMES.md`, and
`docs/UPDATES.md` in https://github.com/AimbotChris/CodeSwarm.

## Shared identity

Read [DESIGN.md](../DESIGN.md) for the shared identity and current product
vocabulary. Coordinate changes to the site palette, bee or wordmark with the
app spec. Use synthetic data for all product captures.

## Assignment for the website agent

Update the CodeSwarm website to explain the current product, prioritizing T3 Code
and the private remote-worker experience. Inspect the website repository and its
own agent/design instructions first. Preserve existing identity assets unless the
owner explicitly requests a redesign. This is a content/product-alignment handoff,
not authorization to publish a production deployment or change repository visibility.
Implement and test the site changes, then report the preview/build results and any
remaining deployment step. Do not require access to a real worker or credentials
to write or test the site.

## Positioning

Suggested headline: **Your own computer. Your coding agents. Reachable wherever you work.**

Suggested supporting copy: **CodeSwarm OS is a lightweight Debian workstation for
x86_64 PCs and thin clients. Run T3 Code with your chosen coding tools, connect your
own devices through Tailscale, and manage the machine through a private browser
desktop. Bring your own provider accounts.**

Use a visible **prototype / self-build** status. It is not a hosted agent service,
not a guaranteed zero-setup appliance, and not an official OpenAI, Anthropic,
Debian, T3, or Tailscale product. No managed subscription or price is established
in this repository. Original source is GPL-3.0-only; bundled third-party software
retains its own licenses and terms.

## Current features and precise claims

| Feature | What the site may say | Important boundary | Source |
| --- | --- | --- | --- |
| T3-first workflow | T3 Code is the default coding workspace/startup choice. Home opens it locally and provides Pair T3 for a remote client. | T3 server runs in the logged-in user's session and stops on logout; a reboot alone does not restore an authenticated provider session. | `product/code-swarm-workflow`, `product/code-swarm-t3-open`, `product/code-swarm-t3-pair`, `scripts/configure-workflows.py` |
| Lightweight server | Uses the pinned T3 server executable rather than the former desktop package. | Do not advertise running unpinned `npx ... latest` as the image implementation. Current pin is T3 v0.1.4. | `config/toolchain.json` |
| Tool choice | Build with T3, Codex CLI, Claude Code, OpenCode, ChatGPT, and development tools; choose what opens at login. | Tool availability depends on the build selection. Provider accounts, repository credentials and subscriptions remain user-owned; ChatGPT desktop and Codex authentication are separate. | `BUILD-MY-ISO.md`, `builder/recipe.py`, `docs/WORKFLOWS.md` |
| Private remote desktop | Owner-approved browser desktop over Tailscale HTTPS, with web authentication and normal Linux login. After setup, a connection timer reconnects sharing when Tailscale is available. | Off until approved. Tailnet policy controls access. It shares the existing Xorg display; it does not create a headless virtual display. Physical/headless/reboot qualification remains open. | `product/code-swarm-desktop-setup`, `product/code-swarm-remote-helper` |
| Paste controls | Browser panel offers Send to clipboard and Type into field for single-line input such as login fields. | Actual clipboard support depends on the remote application. Password-field typing does not submit the form. Do not claim end-to-end password/clipboard acceptance has passed on hardware. | `product/desktop/`, `product/REMOTE-ACCESS.md` |
| Readable names | Name a computer at first graphical login or later in Home; show the label in setup and configured Workers. | Friendly labels preserve the underlying hostname, Tailscale DNS/peer identity and saved links. T3's own labels and Tailscale admin names remain independent. Offline/unconfigured fleet entries can fall back to the network name. | `product/code-swarm-name*`, `docs/COMPUTER-NAMES.md` |
| Workers console | Local, read-only fleet view for tailnet transport, configured desktop availability, resources and separate T3/ChatGPT process status. | Not a scheduler, job orchestrator, remote shell or fleet update executor. Process status does not mean authenticated, idle, busy or ready to take work. | `fleet/`, `product/code-swarm-status*` |
| In-place maintenance | Management `.deb` packages update existing Debian 13 CodeSwarm installations without making a new VM. Daily checks/downloads and explicit owner-approved APT installation are implemented. | Production CodeSwarm OTA hosting/key distribution is not provisioned. No unattended install/reboot, atomic OS rollback or fleet rollout rings. Bundled provider binaries need separate update review. | `packaging/`, `product/code-swarm-update*`, `docs/UPDATES.md` |
| Owner control | Local password authentication, encrypted keyrings, explicit disk selection, opt-in remote access and recovery tools. | No unattended sign-in, blanket sudo, automatic disk selection or disabled TLS checks. | `README.md`, `AGENTS.md`, installer and product sources |

Do not promote closed-lid power automation as a shipped feature in this checkout:
there is no current power helper/control here. Any work from another checkout needs
separate integration and hardware qualification before it becomes website copy.

## Explain the two remote experiences clearly

1. **Use T3 remotely** to work with projects and coding agents on the worker.
2. **Open the private browser desktop** to operate the Linux desktop, sign into
   tools, paste text, and recover from setup issues.

These are separate endpoints. T3 pairing uses HTTPS port 8443; desktop sharing uses
443. Both use Tailscale, but pairing T3 does not enable desktop sharing, authenticate
Codex, or grant access to private Git repositories. Avoid making users learn these
port numbers in hero copy; put technical details in setup documentation.

## Suggested page structure

- Hero: own hardware, T3-first coding, private access, prototype status.
- Three-step overview: build/install → sign into tools and connect Tailscale → pair
  T3 or open the desktop. Show owner approval as part of the flow, not a hidden step.
- Tool choices: T3 first, followed by the optional supported tools.
- Remote desktop section: screenshots or clearly labeled mockups of setup and paste.
- Name and manage workers: friendly names, separate process/transport states.
- Updates section: in-place package maintenance now; production OTA channel pending.
- Getting started: link to the repository and agent-guided build instructions.
- Honest limitations/FAQ: accounts, credentials, hardware, first login, remote
  desktop versus T3, and updates versus full image installation.

Recommended primary CTA: **Build your own CodeSwarm** linking to the repository's
README/build prompt. Secondary CTA: **View source** or **Read setup guide**.
Do not add a working-looking public ISO download button: the project does not host
public installer images. Personal test ISOs/packages and their paths are private
artifacts, not website download assets. Never include real hostnames, tailnet names,
IP addresses, account addresses, pairing links or passwords in screenshots/copy.
Use synthetic names like **Office Mini** and **Atlas** for examples.

## Validation evidence — do not collapse these distinctions

- Source: all 128 Python tests passed on Debian 13 with no skips, including a
  real-nginx regression test for the redirect and authentication gate. Three
  JavaScript suites cover fleet and paste behavior; source audits also passed.
- Packaging: management 0.3.1 builds on Debian 13. Version 0.3.0 was installed on an existing
  worker; dpkg and the enabled/active download timer were verified.
- Live access: a T3 HTTPS endpoint answered HTTP 200; after owner setup, the direct
  browser-desktop endpoint answered HTTP 401 with its expected authentication gate.
  This is reachability/authentication-gate evidence, not a successful desktop login.
- A real root-URL redirect bug was found: 0.3.0 advertised the internal HTTP port.
  Source for 0.3.1 fixes it with relative nginx redirects. The direct desktop path
  is a workaround on existing 0.3.0 installs. The new package is not yet deployed.
- Actual provider login/job execution, desktop clipboard typing, cold boot and
  reconnect, and physical hardware/headless qualification are not established.
- A private earlier T3 image has been used in a VM. No newly rebuilt ISO containing
  every current management change has completed fresh image acceptance.
- Signed APT repository generation and synthetic signature/tamper checks exist;
  a production release host, key-distribution chain and active CodeSwarm OTA channel
  do not. Do not call this a deployed automatic OS update service.

## Website acceptance checklist

- T3 is visually and verbally primary; ChatGPT remains an optional workflow.
- Every feature claim matches the source/limits table above.
- Remote desktop and T3 pairing are explained separately.
- Names are called friendly labels, without promising DNS/T3-label migration.
- In-place maintenance is distinguished from a production OTA service.
- No public ISO, ready-to-run image, provider sign-in or hardware-validation claims
  without new evidence supplied by the owner.
- Existing logos/identity are preserved, mobile layouts checked, links verified,
  and the site's actual build/test commands run.
- No secrets or real-machine identity appear in repository assets or screenshots.
- Handoff back with changed pages, test results, remaining limitations and deployment
  state. If scope expands to publishing, follow the user's explicit deployment request.

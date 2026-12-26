# Agent-guided & Studio local ISO build

Use either **CodeSwarm Studio** (local browser wizard) or your coding agent to
configure and build a CodeSwarm ISO locally. There is no hosted builder, uploaded
recipe, hosted ISO, or cloud account service.

## Fastest option: CodeSwarm Studio (local web onboarding UI)

```sh
python3 builder/onboard.py
```

This opens a 5-step local web studio at `http://127.0.0.1:8767` (loopback-only,
CSRF-protected, zero external dependencies):
1. **Box & Identity** asks for the destination processor separately from your build computer. Enter the destination’s optional RAM and disk capacity to include them in the local recipe. Confirm your account, timezone, Git identity and SSH public keys.
2. **Tools & Mode:** pick tools, startup choice, **Agent Mode** (no sleep, performance CPU, panic reboot, linger, WAN firewall, Debian security-only updates, passwordless `sudo`), optional **Unattended Single-Disk Install** (`SINGLE-DISK-ERASE`, fails closed if `!= 1` non-USB internal disk), and first-boot **Settings & Private Desktop** web password.
3. **Networks & Sign-Ins:** optional per-box Wi-Fi, Tailscale auth/OAuth key, Claude `setup-token`/API key, Codex API key or throwaway device-auth mint, OpenCode JSON, and per-box GitHub SSH keypair (+ optional `gh ssh-key add` and PAT).
4. **Review ONE Plan & Assemble:** reviews every item by source (never displaying secrets), packs `code-swarm-enrollment.tar` (`0600`) + `recipe.json` + `REVOKE.md` into a mode-`0700` folder outside the repo.
5. **Build & Flash:** runs clean ISO build once, personalizes in ~2 seconds via ISO-root `xorriso`, and lists external physical USB drives for safe `flash-usb`.

## Ask only what you need (agent-guided CLI flow)

Inspect the host OS, CPU, available memory/disk and existing virtualization tools
yourself. Do not ask the user to diagnose their computer or choose a hypervisor.
Then ask in plain language:

1. **Which tools would you like?** Offer ChatGPT, T3 Code, Codex CLI, Claude Code,
   OpenCode, and Development tools. Explain that Git, a browser, a terminal and
   recovery tools come with every image. Development tools adds Node.js/npm and a
   C/C++ compiler. If unsure, suggest T3 Code as the daily workflow, with Codex CLI
   or Claude Code so T3 has a provider. ChatGPT stays optional.
2. **What should open when you log in?** Offer one selected tool, Terminal, or Home
   only. Suggest T3 Code unless the user wants something else. Explain that it can
   be changed after installation.
3. **Public workstation ISO or personalized agent-box ISO?**
   - **Public workstation ISO:** stays 100% credential-free and interactive.
   - **Personalized agent-box ISO:** collect per-box revocable credentials via
     `python3 builder/onboard.py` or `python3 builder/collect.py` (mode-`0600` files
     or hidden prompts only—never paste secrets into chat, git, or argv), then
     remaster the clean ISO in ~2 seconds with `builder/mac.py personalize --bundle ...`.

Use answers already supplied instead of repeating questions. If T3 is selected
without a bundled provider, ask which of Codex CLI, Claude Code or OpenCode to add.
Do not silently add an unchecked provider. Use a new folder outside the repo for output
unless the user supplies another location. Summarize their choices in ONE plan before
collecting secrets or starting substantial downloads.

Do not automatically accept a default checklist as the user's answer. `BUILD-MY-ISO.md`
is a recipe template for the agent to fill, not another form the user must complete.

## Save a recipe and check it

Save confirmed answers in a local JSON file outside the source tree. This schema
is deliberately closed: no arbitrary package names, download URLs or shell commands.

```json
{
  "schema": 1,
  "tools": ["t3", "codex"],
  "startup": "t3"
}
```

Tool IDs: `chatgpt`, `t3`, `codex`, `claude`, `opencode`, `development`.
Startup values: selected tool IDs except `development`, plus `terminal` and `none`.
An empty tool list with `terminal` or `none` is a valid base-only image.
An edited copy of `BUILD-MY-ISO.md` is accepted too. Never edit tracked vendor pins
or the source allowlist to implement ordinary user choices.

```sh
python3 builder/recipe.py check --recipe /path/to/my-workflow.json
```

Use the host's Python command (`py -3`, `python`, or `python3`). The portable recipe
helper uses only Python's standard library and does not require Tk, Node or Lima.
It validates selections before creating a source bundle. It never executes content
from the recipe.

## Choose the local build environment

Select the architecture of the computer that will boot the installer. Run
`uname -m` on that computer, or check System type in Windows Settings.

- **x86_64 / amd64** is the supported 64-bit Intel or AMD target. Apple Silicon
  build computers use x86_64 emulation for this target.
- **aarch64 / arm64** is a [Debian 13 architecture](https://www.debian.org/releases/trixie/arm64/ch02s01.en.html).
  An ARM64 CodeSwarm port still needs a matching boot chain, kernel, verified
  provider binaries and boot testing on the intended hardware. Studio stops before
  assembly when this option is selected.

Studio records `destination.architecture` in the recipe. Optional `ram_gib`
and `disk_gb` are reference values for the local plan and stay out of the
clean image. Editing these fields clears previous build and flash selections.
Older JSON recipes and the Markdown template continue to target amd64.

**macOS:** use the existing isolated Lima/QEMU front end and its prerequisites in
[MAC-BUILDER.md](MAC-BUILDER.md). Pass the confirmed recipe:

```sh
python3 builder/mac.py doctor --output /path/to/new-output
python3 builder/mac.py build --recipe /path/to/my-workflow.json --output /path/to/new-output
```

**Windows or Linux:** use a dedicated disposable Debian 13 amd64 VM through an
available local hypervisor. This is agent-operated VM provisioning; there is no
tested automatic host launcher for these platforms yet. Do not call the macOS
launcher on another OS or run the guest script on the developer's host. Use only
an actual isolated VM with no physical disk passthrough, shared home, SSH-agent
forwarding or copied profiles. A generic container or the host's WSL distribution
does not satisfy that isolation boundary.

If a suitable backend is missing, explain the specific prerequisite and whether
installation requires administrator action. Follow the agent's permission policy.
Do not disable host security, install unreviewed helpers, or fake a completed build.
If local VM execution is unavailable, stop with the recipe preserved and state
exactly what is needed. A chat-only agent cannot build an ISO on the user's machine.

Use at least 8 GiB host RAM and 45 GiB free disk as initial checks; the VM reserves
2 CPUs, 4 GiB RAM and a 64 GiB sparse disk. Leave room for outputs outside that disk.
ARM hosts need x86_64 emulation; expect long builds. The pinned base image URL and
SHA512 in `builder/lima.yaml` can be used for equivalent VM provisioning. Verify
the digest before boot; don't replace missing pinned inputs with `latest`.

For an equivalent agent-provisioned VM:

1. Create a new, isolated builder. Confirm guest `uname -m` is `x86_64`, APT's
   architecture is `amd64`, and `/etc/os-release` is Debian 13. Provision Python 3
   and OpenSSH if the chosen base image needs them. Establish guest access without
   importing the user's account keys or agent; use VM-specific access instead.
2. Prepare a source archive on the host:
   `python3 builder/recipe.py bundle --recipe /path/to/my-workflow.json --output /path/to/new-source.tar`.
   This exports only the source allowlist, a validated `config/workflow.json`, and
   source hashes. It contains no vendor binaries or user configuration.
3. Copy it into the guest with the hypervisor's file-copy mechanism or dedicated
   SSH connection. In that disposable guest only, create `/work`, extract the
   archive there, and write `codeswarm-builder-v1` to `/etc/code-swarm-builder`.
   Never overwrite an existing VM/workspace or create this marker on the host.
4. In that VM only, run `sudo bash /work/builder/guest-build.sh`. Keep showing the
   user meaningful build progress; do not report success until it exits successfully.
5. Transfer `/work/output/` to the user's new local output directory. Verify the
   ISO's SHA256 on the host against `SHA256SUMS`. Preserve workflow, package,
   toolchain and source manifests with the image.
6. Stop the task-owned VM. Remove only task-owned disposable state after preserving
   output; do not delete pre-existing machines or unrelated caches.

## Finish simply and honestly

Return the ISO's local path, checksum, selected tools and startup choice. Clearly
separate "build completed" from VM boot/install tests, real provider sign-in, and
physical-hardware acceptance. Follow [STATUS.md](STATUS.md) for release testing.
Never upload an ISO, create a release, change repository visibility, write a USB,
or install onto a physical disk as part of this build request.

The base includes dormant owner-controlled Tailscale/remote setup tools, with no
enrollment or remote access enabled. A custom recipe cannot add arbitrary tools
yet. If someone asks for another tool, explain that it needs a reviewed project
addition rather than silently downloading and executing an installer.

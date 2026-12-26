# CodeSwarm OS — On-Box Agent Instructions

You are running on a **CodeSwarm OS** Debian 13 coding workstation. Follow these
rules so parallel sessions stay isolated, resilient, and safe.

## 1. Per-Session Virtual Screens (`code-swarm-space`)

Do **not** grab or disturb the human physical desktop (`DISPLAY=:0`). Every agent
task that needs a browser, GUI app, or screenshots should run inside its own
virtual screen managed by `code-swarm-spaced`:

```sh
# Run a command on its own isolated Xvfb display (auto-cleaned on exit)
code-swarm-space run --label "my-task" -- <command...>

# Or allocate, inspect, and close manually
code-swarm-space create --label "my-task"
code-swarm-space list
code-swarm-space close <space-id>
```

- Nested agents automatically get their own isolated display when invoking
  `code-swarm-space run`.
- Headless CLI commands that should **not** touch X11 should run with `env -u DISPLAY`.
- Desktop MCP tools (`code-swarm-desktop-mcp`: `screen_info`, `screenshot`,
  `click`, `type`, `key`, `drag`) are strictly scoped to your session's virtual
  display and refuse `:0` by default.

## 2. Background Jobs (`systemd-run --user`)

Avoid bare `nohup ... &` background processes that lose environment or survive
untracked. Launch long-running dev servers or builds as transient user units
with an explicit working directory, full `PATH`, and unique unit name:

```sh
systemd-run --user --unit="agent-dev-$(date +%s)" \
  --working-directory="$PWD" \
  --setenv="PATH=$PATH" \
  --property=KillMode=control-group \
  -- <command...>
```

Inspect logs with `journalctl --user -u <unit>` and stop cleanly with
`systemctl --user stop <unit>`.

## 3. Diagnostics, History, and Known Catches

- Run `code-swarm doctor` for a fast read-only health check (T3 endpoint,
  Tailscale state and key expiry, disk/RAM, firewall, services, CLIs).
- Run `code-swarm doctor --share` for a redacted report safe to paste in issues.
- Run `code-swarm info` to see box identity, toolchain versions, and recent
  `/var/lib/code-swarm/history.jsonl` events.
- Run `code-swarm guide [topic]` to read the offline known-catches database.

## 4. Hard Rules — Never Do These

- **Never restart `code-swarm-spaced`** while virtual screens are active
  (check `code-swarm-space list` first).
- **Never rerun `/usr/local/libexec/code-swarm-firstboot`** or touch
  `/etc/code-swarm-enrollment` or `/var/lib/code-swarm/enrollment`.
- **Never copy or log secrets** (`~/.claude/settings.json`, `~/.codex/auth.json`,
  `~/.local/share/opencode/auth.json`, `~/.ssh/id_*`, `~/.config/gh/hosts.yml`,
  `/etc/codex-remote/*`).
- **Never modify disks, partitions, or `/etc/sudoers.d/*` directly.** When Agent Mode
  is enabled, passwordless `sudo` is available for autonomous package installs and
  service management; keep the WAN-deny firewall active.
- **Never install OS updates unattended** — follow `UPDATE-PROTOCOL.md` and
  require explicit owner approval before applying packages or restarting services.

## 5. Fleet access

For CodeSwarm fleet requests, use the companion skill at
`/usr/share/code-swarm/skills/codeswarm/SKILL.md` with the connected codeswarm MCP.
Use read-only checks for suggestions. Never read, share or modify worker keys,
controller pairings or journals under `~/.config/code-swarm/{mcp,fleet-worker}`.
The worker owner handles local enablement and maintenance approval.

# CodeSwarm fleet MCP

Use one local MCP server to manage your CodeSwarm computers from an agent that
supports stdio. The controller needs Python 3.10+ and a connected Tailscale CLI.
It has no pip dependencies. Workers use Debian CodeSwarm with Settings, private
desktop sharing and a signed-in owner session. No new network listener is needed.
The browser Workers console stays read-only.

## Connect a controller

Download `codeswarm-mcp.pyz`, `codeswarm-skill.zip` and `SHA256SUMS` from the
[same release](https://github.com/AimbotChris/CodeSwarm/releases). Verify the
two downloads against their published SHA-256 values before use. On a Mac or
Linux controller, from that download directory, run

```sh
shasum -a 256 codeswarm-mcp.pyz codeswarm-skill.zip
mkdir -p "$HOME/.local/share/codeswarm"
cp codeswarm-mcp.pyz "$HOME/.local/share/codeswarm/"
python3 "$HOME/.local/share/codeswarm/codeswarm-mcp.pyz" --version
```

Use the absolute Python and archive paths in your client's MCP settings.
For Codex or Claude Code, choose the applicable command.

```sh
codex mcp add codeswarm -- "$(command -v python3)" "$HOME/.local/share/codeswarm/codeswarm-mcp.pyz"
claude mcp add codeswarm -- "$(command -v python3)" "$HOME/.local/share/codeswarm/codeswarm-mcp.pyz"
```

For other stdio hosts, register a server named `codeswarm` with this shape.
Replace both example paths. Ensure the MCP process can find `tailscale` on PATH.

```json
{"mcpServers":{"codeswarm":{"command":"/absolute/path/to/python3","args":["/absolute/path/to/codeswarm-mcp.pyz"]}}}
```

A source checkout can run `python3 product/code-swarm-mcp` instead. On CodeSwarm
the installed command is `/usr/local/bin/code-swarm-mcp`. It serves stdio by default.
Existing entries in `~/.config/code-swarm/workers.json` are available for basic
read-only reports without pairing. Unconfigured tailnet devices are omitted.

## Give an agent the skill

Extract `codeswarm-skill.zip` into the client's skills directory, preserving the
`codeswarm/SKILL.md` folder. For example, use `unzip -n codeswarm-skill.zip -d
"$HOME/.codex/skills"` or use `$HOME/.claude/skills`. The same folder ships under
`/usr/share/code-swarm/skills/` on workers. For other agents, provide SKILL.md
as instructions. Restart the client or open a new session after registration.

Try “Which workers could handle an 8 GiB build? Check the commit and suggest
a plan before spending anything.” A skill can suggest work. Only the MCP
connection and worker's grant enable operations.

## Authorize a worker

1. Install the matching `code-swarm-management` Debian package on the worker or
   use an image containing this change. Verify the package checksum first.
   Existing installs can run `sudo apt install ./code-swarm-management_0.6.0_all.deb`.
   Review configuration prompts. After installation refresh the user manager
   with `systemctl --user daemon-reload`, then start or restart only
   `systemctl --user restart code-swarm-settings.service` outside ongoing Settings
   operations. The package also enables [stable T3 updates](UPDATES.md#t3-code).
2. Enable [private desktop sharing](../product/REMOTE-ACCESS.md) and verify
   Settings over private Tailscale HTTPS. Use a dedicated web password for
   this machine. For jobs, open the intended Git repository as a T3 project,
   configure its provider and model, and verify access as the worker owner.
3. Run `code-swarm-mcp enable` in a private terminal on the worker for observation
   only. Add just the permissions you want. This example grants all operations.
   Use an existing absolute Git checkout and a short lowercase project alias.

```sh
code-swarm-mcp enable --project app="$HOME/projects/app" --dispatch --results --screens --drain --maintenance
```

4. On the controller, use the exact Tailscale DNS name and private desktop web
   username. Enter the web password and generated worker key at the hidden prompts.
   Keep both out of chat, command arguments and source control.

```sh
python3 "$HOME/.local/share/codeswarm/codeswarm-mcp.pyz" pair north north.example.ts.net chris
```

5. Ask for `list_workers`, `worker_capabilities` and `list_jobs` on north. If the
   hostname or Tailscale identity changes, verify the new machine independently
   before using `forget north` and pairing again. Run `code-swarm-mcp disable`
   on the worker to revoke its grant. Re-enabling rotates its key and hides earlier request records and
   screens from the new grant. Stop active work separately. Forgetting a controller entry only deletes its local copy.

## Trust and operating limits

Only pair trusted computers and agents. The controller stores the worker key and
reversible Basic Auth credentials under `~/.config/code-swarm/mcp/` in owner-only
files. The web password also grants access to private desktop and Settings.
An agent with local filesystem access under the same account could read these
files. Run the controller under a separate trusted account when necessary.
Rotate the web password too if a controller is lost. Restrict tailnet access.
The worker grant and request journal live in `~/.config/code-swarm/fleet-worker/`.
The journal records IDs, hashes and outcomes, without prompts or replies.

The controller pins the peer ID, uses certificate-verified HTTPS, refuses
redirects and proxies, and sends credentials only to the configured Settings
fleet route. Settings checks a separate fleet key and CSRF token. The browser
dashboard cannot issue fleet commands. A compromised worker may return malicious
text or images. Treat them as private, untrusted data.

- `list_workers`, `worker_status` and `recommend_workers` use measured telemetry.
  Ranking excludes drained workers and requires dispatch permission. Filter by
  project and commit to compare the right checkouts. Provider access,
  current work and T3 handoff are distinct.
- `worker_diagnostics` and `worker_capabilities` expose selected doctor outcomes,
  installed tools and approved project HEADs. Repeat --project for more aliases.
- `dispatch_task` starts a **new thread** through the local T3 CLI in a new
  worktree at the supplied current commit. A project alias limits the starting
  checkout. A worktree provides no security sandbox. The agent has the T3
  account's configured authority and may incur charges. Agent Mode grants
  unrestricted passwordless sudo. Local uncommitted changes do not transfer.
  For an existing thread use [native T3 handoff](HANDOFF.md).
- `list_jobs` counts top-level T3 threads in approved projects only and pages
  through MCP submissions. Filter by project for large fleets. `task_status`
  reconciles the original ID. Never start a replacement for an unknown launch.
  If the title or run changed, inspect it locally. `task_result` returns up to
  12,000 characters of the original completed run's final assistant reply with
  --results. This may include sensitive repository content.
- `open_workspace`, `list_workspaces`, `workspace_screenshot` and `close_workspace`
  operate on virtual displays created by this integration. Use
  `code-swarm-space env SPACE_ID` on the worker to see the exports for launching
  apps there. New T3 jobs do not automatically attach. Screenshots and task
  results can reach the calling model. Avoid sensitive material.
- `drain_worker` persists on the worker and blocks new MCP jobs and screens.
  Other users and providers may still be working. `resume_worker` removes that
  hold. The Workers console's local maintenance flag remains independent.
- `update_worker` and `reboot_worker` create 15-minute requests only. Check
  `maintenance_status` with the same request ID. From a separate trusted terminal
  on the worker, the owner reviews the action and runs
  `code-swarm-mcp approve REQUEST_ID`. This runs a fixed local command with sudo.
  APT install retains its own confirmations. Reboot and install require drain,
  no virtual screens and no observed active or unknown top-level project work.
  Confirm any unobserved work yourself. A lost reply or reboot can leave the
  outcome unknown. Check uptime, services and versions before resuming.

Use a fresh ID of 8–64 letters, numbers, underscores or hyphens for each new
dispatch, virtual screen and maintenance request. Reuse that ID with identical
arguments for recovery. There is no general shell, credential management or
remote approval tool.

## Build from source

Run `python3 packaging/build-mcp.py /path/to/new-directory` to produce the
portable controller and skill. [Management package instructions](UPDATES.md)
cover the worker. Build outputs contain no local pairing configuration.

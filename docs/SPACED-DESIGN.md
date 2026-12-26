# Per-Session Virtual Screens (`code-swarm-spaced`) — Design Note

## Goals
1. Give each coding agent session its own isolated X11 virtual display on demand, so parallel threads never fight over mouse, keyboard, or windows.
2. Never disturb the human's physical desktop (`:0`).
3. Keep all display sockets and Xauthority cookies inside a per-user `0700` runtime directory (`$XDG_RUNTIME_DIR/code-swarm-spaces/`), never in shared `/tmp`.
4. Never block screen creation on Tailscale or network state.
5. Let the owner inspect any active space read-only and deliberately take over behind existing authentication.

## Architecture
- **Display server:** `Xvfb` (lightweight, headless, zero physical GPU/EDID dependency, fast startup ~50–150ms). Optional lightweight `openbox` window manager per space when installed.
- **Display allocation:** `:20` through `:49` (capped at `MAX_SPACES=8` concurrent spaces per user by default). Each space receives a dedicated 128-bit `MIT-MAGIC-COOKIE-1` Xauthority file (`0600`) when `xauth` is installed, and `-nolisten tcp`.
- **Control socket:** Unix domain socket `$XDG_RUNTIME_DIR/code-swarm-spaces/spaced.sock` (`0600`, inside a `0700` directory). Line-delimited JSON RPC (`ping`, `create`, `list`, `close`, `watch`).
- **Session lifecycle:**
  - `code-swarm-space run --label <name> -- <cmd...>` allocates a fresh space, exports `DISPLAY`, `XAUTHORITY`, and `CODE_SWARM_SPACE_ID` (allocating a new nested display even if called from inside an existing space), and tears down the display on process exit.
  - Headless subcommands invoked with `env -u DISPLAY` remain headless.
  - `code-swarm-spaced` automatically reaps spaces whose owning `owner_pid` or `Xvfb` process has exited.
- **Desktop MCP tools (`code-swarm-desktop-mcp`):** stdio JSON-RPC 2.0 server exposing `screen_info`, `screenshot`, `click`, `type`, `key`, and two-step `drag` (for Openbox compatibility), checking the live space ID, virtual display and owner-only Xauthority before every action.
- **VNC watch/takeover** uses a loopback-only TigerVNC listener. Watch
  disables pointer and keyboard input. The CLI prints the owner-only password
  file path for a local viewer. Use the viewer’s password-file option. Each
  new listener gets a fresh credential, removed when the space closes.

- **Update guardrail:** `code-swarm-update-helper install` checks active virtual screens before applying package updates so running agent browsers are not silently killed.

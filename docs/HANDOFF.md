# Handoff compatibility and pilot gate

Investigation started from CodeSwarm main `ee94e6ae26cabab4ea09edd531bc1bbc6e2b8872`.
No tested cross-machine pair yet. Keep the source awake until you verify the destination.

## Current builds

CodeSwarm resolves the latest stable T3 release at fetch time. Installed workers
also check for updates. A running server can lag behind the CLI until its next
start. Record both machines’ running versions and test a real destination receipt
before relying on handoff. The historical investigation below applies to v0.1.4.

## Historical v0.1.4 smoke

The SHA256-verified Linux x64 v0.1.4 archive ran in an isolated Debian 13.7
amd64 guest. With an empty home and synthetic Git project, its CLI and server
reported/ran the same release. The loopback web root answered successfully,
`project add` succeeded and `thread list --json` returned an empty array.
This tests local owner CLI access. It says nothing about account sign-in or
activity outside that project. No production machine versions were checked.

The blocker is specific to the [v0.1.4 tag](https://github.com/pingdotgg/t3code/tree/783581d461dc72cdd8f78fc8abb4ad536dfc4547).
Its [CLI](https://github.com/pingdotgg/t3code/blob/783581d461dc72cdd8f78fc8abb4ad536dfc4547/apps/server/src/cli/thread.ts)
offers list, start, send and show. The local CLI obtains a temporary full-access
owner session, so never expose it via the fleet server. The
[transfer tool](https://github.com/pingdotgg/t3code/blob/783581d461dc72cdd8f78fc8abb4ad536dfc4547/apps/server/src/mcp/toolkits/thread/tools.ts#L164-L191)
forks or merges context and reports status. The
[RPC contract](https://github.com/pingdotgg/t3code/blob/783581d461dc72cdd8f78fc8abb4ad536dfc4547/packages/contracts/src/rpc.ts)
has peer links but lacks the cross-machine handoff methods. The tag's
[linked delegation](https://github.com/pingdotgg/t3code/blob/783581d461dc72cdd8f78fc8abb4ad536dfc4547/docs/user/remote-access.md#L274-L313)
starts separate work. No native move command, UI or destination receipt was found.
Never substitute launch or delegation silently. A new thread requires a separate
owner choice, a reviewed summary and a clear new-thread label.

## What changed upstream

Source review at `ffe28430ab9dd5918e8648233f59c0caccb71c49` only.
The [native UI](https://github.com/pingdotgg/t3code/blob/ffe28430ab9dd5918e8648233f59c0caccb71c49/docs/user/remote-access.md#continue-a-thread-on-another-machine)
offers **Continue on another machine**. The
[agent tool](https://github.com/pingdotgg/t3code/blob/ffe28430ab9dd5918e8648233f59c0caccb71c49/packages/contracts/src/orchestratorMcp.ts#L855-L882)
returns a proposal requiring user confirmation. The
[client RPC](https://github.com/pingdotgg/t3code/blob/ffe28430ab9dd5918e8648233f59c0caccb71c49/packages/contracts/src/rpc.ts#L1066-L1097)
starts an asynchronous handoff. Only the
[departed state](https://github.com/pingdotgg/t3code/blob/ffe28430ab9dd5918e8648233f59c0caccb71c49/packages/contracts/src/orchestrationV2.ts#L195-L231)
identifies the destination thread. No supported standalone external move API
with a retrievable destination receipt was established. An internal RPC is
insufficient grounds to implement an external client.

Use T3's native screen on a qualified pair. Evaluate the documented
[read-only MCP tools and events](https://github.com/pingdotgg/t3code/blob/ffe28430ab9dd5918e8648233f59c0caccb71c49/docs/user/outside-agents.md)
for independent destination confirmation. Verify the actual granted scope,
pagination, coverage, event gaps and reconnect reads. Never forward raw thread
responses, prompts, paths, tokens or arbitrary titles to Workers. Only approved
labels and counts may leave the observer. The current broker lacks this scope.
Direct provider jobs remain unobserved.

## Repeat the checks

Run `python3 tests/preview_fleet.py` and visit http://127.0.0.1:8766 for a
synthetic preview without Tailscale or worker requests. Stop with Ctrl+C.
Running T3 alone leaves handoff unknown. A greeter or local maintenance hold
blocks it. Existing Workers configuration accepts optional `"maintenance": true`
inside a peer entry. This advisory flag applies to this controller only. It cannot
drain a worker or authorize installation.

For the native smoke check, use a fresh disposable amd64 Debian VM with Git and
curl, an unprivileged test user and no credentials. From the source directory run

```sh
set -eu
lab=$(mktemp -d)
python3 - "$lab" <<'PY'
import pathlib, runpy, subprocess, sys
lab = pathlib.Path(sys.argv[1])
pin = runpy.run_path('product/codeswarm_t3.py')['latest']()
print(pin['version'], pin['sha256'])
tools = runpy.run_path('scripts/toolchain.py')
archive = lab/'pin.tgz'
subprocess.run(['curl','-fsSL','--proto','=https',pin['url'],'-o',archive], check=True)
if tools['digest'](archive) != pin['sha256']:
    raise SystemExit('checksum mismatch')
tools['extract'](archive, lab/'full')
(lab/'t3').symlink_to(lab/'full'/pin['member'])
PY
export HOME="$lab"
cd "$lab"
git init -q demo
cd demo
git -c user.name=Synthetic -c user.email=lab@example.invalid commit --allow-empty -qm base
"$lab/t3" --version
"$lab/t3" thread --help
"$lab/t3" serve --host 127.0.0.1 --port 3773 >"$lab/server.log" 2>&1 &
pid=$!
trap 'kill "$pid" 2>/dev/null || true' EXIT
curl -fsS --retry 60 --retry-connrefused --retry-delay 2 http://127.0.0.1:3773/ -o /dev/null
"$lab/t3" project add "$PWD"
"$lab/t3" thread list --project "$PWD" --json
```

For an exact image retest, use the T3 entry from its exported toolchain manifest
in place of the live lookup. Keep the full archive layout. Extracting just the executable failed to resolve
`@cursor/sdk`. Keep any server diagnostics private and discard the VM.

## Next acceptance test, still pending

1. Qualify an immutable newer pair on disposable guests first. Verify hashes,
   upgrade compatibility with synthetic sessions/settings and licensing. Obtain
   explicit approval for the named Mac, one destination, provider, test repository
   and time window before a real pilot. Use existing private access, least
   privilege and separately provisioned Git and provider access.
2. Block on unknown capability, stale data, maintenance, a busy source, insufficient
   capacity, conflicting history or missing setup. Require an active owner login
   and unlocked keyring. Only allow setup from reviewed owner configuration.
3. Start with a synthetic repository with one unpushed commit, a tracked edit,
   a new nonignored file and an ignored .env sentinel. Record HEAD, index tree,
   binary diffs and file hashes privately. From the idle thread menu select the
   linked destination. For a missing project review **Add project and move**.
   Repeat with the same canonical remote and a dirty checkout already on the
   branch. Confirm a separate worktree, identical commit and intended changes,
   absent sentinel and unchanged original checkout, index and branch. Never reset.
4. Record a durable attempt ID before offering a move. Follow the source's native
   destination link. After lost responses, reconnect or duplicate clicks, reconcile
   the same attempt and thread before any retry. Ambiguous results stay unknown.
   Test denied Git access and dropped connections. Confirm exactly one run.
5. Require checking, transferring and destination acceptance evidence in sequence.
   An idle imported thread is moved. Surface pending approvals as blocked. Verify
   the expected environment, thread, workspace and requested run independently.
   Disconnect the controller and verify a deterministic test artifact and completed
   run from the destination. Keep close-laptop advice disabled until this passes.

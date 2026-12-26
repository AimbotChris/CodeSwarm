# CodeSwarm OS — Config-Layer Update Protocol

Signed Debian packages arrive through the APT maintenance flow (`UPDATES.md`).
For non-package product configs, scripts, and overlay updates, follow this
three-way protocol so local owner changes are never silently overwritten and
running agents are never abruptly killed.

## Steps

1. **Check active virtual screens and running work**
   ```sh
   code-swarm doctor
   code-swarm-space list
   ```
   Never restart `code-swarm-spaced` while virtual screens are active.

2. **Preview the three-way diff (`--dry-run`)**
   ```sh
   code-swarm-config-update --base /path/to/old-release --new /path/to/new-release --target /
   ```
   Each file is classified strictly by SHA-256:
   - `apply`: installed file matches `base` (or is new) → safe to update.
   - `kept_local`: installed file differs from both `base` and `new` → preserved untouched for manual merge.
   - `already_current` / `unchanged`: skipped.

3. **Apply with automatic backup and resume safety**
   ```sh
   sudo code-swarm-config-update --base /path/to/old-release --new /path/to/new-release --target / --apply
   ```
   - Writes a mode-`0600` backup tarball to `/var/backups/code-swarm-updates/` before changing any file.
   - Tracks progress in `in-progress.json` so an interrupted run can be safely resumed.
   - Appends an audit entry (`applied`, `kept_local`, `backup`, `services_restarted: false`) to `/var/lib/code-swarm/history.jsonl`.
   - **Never restarts services automatically.**

4. **Review and restart deliberately**
   Review any `kept_local` files, confirm with the owner, and restart only the affected services (or schedule a reboot).

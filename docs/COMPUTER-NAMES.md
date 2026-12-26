# Computer names

At the first graphical login, Home opens a short setup guide beginning with **Name this computer**. Choose a name
such as **Office Mini**, **Atlas**, or **Garage Worker**, then approve the normal
administrator prompt. Choose **Choose a name** to open the naming window. **Skip this step** continues the guide without saving a name; **Finish later** keeps your place for the next login. You can rename any time through **Home → Settings → Computer name**.

Names can contain 1–48 letters, numbers, spaces, periods, underscores, parentheses,
hyphens and apostrophes. International letters are supported. Names are labels,
not identifiers; two computers can have the same label, with their network address
shown separately in Workers to distinguish them.

The root-owned `/etc/code-swarm/computer-name` persists across logins and management
package updates. No per-machine name is baked into the installer or package.
Home refreshes the name within five seconds. Newly opened Tailscale and private
desktop setup windows show it. Configured Workers displays the name from fresh
worker telemetry; unavailable/unconfigured telemetry falls back to Tailscale's
hostname. Existing installations need the new status broker running (on its next
normal restart) and an updated fleet controller to display names remotely.

Renaming does not change the Linux hostname, Tailscale DNS name, peer ID, Serve
routes, Linux account, or saved connection URLs. This preserves existing T3 and
desktop connections. Tailscale's admin console and T3's own saved environment
labels remain independent; this feature does not rewrite labels in those apps.
The readable name is shared in the existing opt-in worker status endpoint, so
avoid putting private information in it.

The migration package includes naming without enabling remote access or restarting
active sessions. Reopen Home after installing the package to see the naming screen.
No new ISO is required for an existing worker.

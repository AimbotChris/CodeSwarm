# CodeSwarm mark

Project artwork in SVG and PNG formats. This repository does not include vendor
logos or claim endorsement by any bundled tool provider.

## Background variants

- `code-swarm-mark.svg` / `.png`: original amber and charcoal for light surfaces.
- `code-swarm-mark-dark.svg` / `.png`: amber and off-white (`#eeeeee`) for dark surfaces.

Both preserve identical geometry and transparent backgrounds. The native dark
Home uses the dark variant; its PNG is 64×54, matching the original asset.
Render from the vector using `rsvg-convert -w 64 -h 54 -o code-swarm-mark-dark.png code-swarm-mark-dark.svg`.

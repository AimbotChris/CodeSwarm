# CodeSwarm identity

Use [DESIGN.md](../DESIGN.md) for the shared language and [ui.css](ui.css)
for web controls. The app serves these files locally without remote fonts.

- [lockup.svg](lockup.svg) combines the website bracket bee and the CodeSwarm
  wordmark set in Poppins Bold at −0.035em tracking. The letters are outlines.
  See [font credits](../THIRD-PARTY.md) and [OFL-Poppins.txt](OFL-Poppins.txt).
- [code-swarm-mark-dark.svg](code-swarm-mark-dark.svg) is the website's dark
  v2 bee for favicons and system artwork. The transparent 64 × 54 PNG serves
  Tk, Plymouth, LightDM and GRUB. Preserve its bounds and aspect ratio.
- The original light-background artwork remains available as
  `code-swarm-mark.svg` and `code-swarm-mark.png`. Use the dark artwork on
  app surfaces without a white tile.

When changing the mark, update the lockup and render the dark PNG at 64 × 54
from the SVG. Review native output at half size and keep source assets in
`builder/source-files.txt`. Project artwork implies no provider endorsement.

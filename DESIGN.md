---
name: CodeSwarm
description: Shared interface rules for CodeSwarm web tools, native desktop and system screens.
colors:
  ground: "#202326"
  ink: "#f3f1e9"
  muted: "#b9b9b2"
  rule: "#383b3b"
  amber: "#f7b52c"
  on-amber: "#191d1e"
  surface: "#282c2f"
  hover: "#35393b"
  pressed: "#414547"
  edge: "#828580"
  selected: "#413521"
  amber-hover: "#ffc956"
  amber-pressed: "#dfa020"
  ok: "#95dcb2"
  warn: "#ffd483"
  danger: "#ffaaa1"
typography:
  heading:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "clamp(1.75rem, 3.5vw, 2.25rem)"
    fontWeight: 700
    letterSpacing: "-0.035em"
    lineHeight: 1.25
  section:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "1.25rem"
    fontWeight: 700
    letterSpacing: "-0.025em"
  body:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "1rem"
    fontWeight: 400
    lineHeight: 1.5
  surface-name:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "1.125rem"
    fontWeight: 700
  count:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "1.75rem"
    fontWeight: 700
  control:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "0.9375rem"
    fontWeight: 700
  helper:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "0.875rem"
    fontWeight: 400
  status:
    fontFamily: "Poppins, Avenir Next, system-ui, DejaVu Sans, sans-serif"
    fontSize: "0.8125rem"
    fontWeight: 400
  mono:
    fontFamily: "ui-monospace, DejaVu Sans Mono, monospace"
    fontSize: "0.875rem"
    fontWeight: 400
  native-body:
    fontFamily: "DejaVu Sans"
    fontSize: "11pt"
    fontWeight: 400
rounded:
  control: "8px"
  panel: "12px"
spacing:
  actions: "8px"
  row: "12px"
  group: "16px"
  section: "24px"
components:
  button-primary:
    backgroundColor: "{colors.amber}"
    textColor: "{colors.on-amber}"
    padding: "10px 16px"
    rounded: "{rounded.control}"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.ink}"
    padding: "10px 16px"
    rounded: "{rounded.control}"
  navigation-selected:
    backgroundColor: "{colors.selected}"
    textColor: "{colors.amber}"
    rounded: "{rounded.control}"
  entry:
    backgroundColor: "{colors.on-amber}"
    textColor: "{colors.ink}"
    padding: "10px 12px"
    rounded: "{rounded.control}"
---
# CodeSwarm design language

## Overview

Use this specification for every CodeSwarm-owned interface. The visual reference
is [codeswarm.website](https://www.codeswarm.website/), reviewed December 25, 2026.
The website introduces the product. The tools use its identity at working sizes
so people can name a computer, review a change or recover access quickly.

The amber and ivory bracket bee sits directly on charcoal beside **CodeSwarm**.
Use [the complete lockup](brand/lockup.svg) with alt text “CodeSwarm” on the web.
Put the surface name after the divider. The task or computer name gets its own
heading. Reserve **CodeSwarm OS** for the operating system. Preserve Debian
attribution and third-party names. Never add a logo tile, gradient or glow.

The frontmatter defines the tokens. [Shared CSS](brand/ui.css) implements them
offline. [Tk](product/codeswarm_ui.py) and [system themes](config/branding/)
translate the same roles into native controls. This supersedes the November
desktop color direction and the old Studio, Settings and Workers palettes.

## Colors

The first five colors come directly from the site. Use ground for the window,
ink for headings and labels, muted for supporting text, rule for quiet separators
and amber for the next action, links, selection and keyboard focus. The site's
dark button text is on-amber. The remaining colors support app states.

| State | Treatment | Required signal |
| --- | --- | --- |
| Primary | Amber fill with on-amber text, then amber-hover and amber-pressed | Specific verb and object |
| Secondary | Surface with ink text and edge border, then hover and pressed | Back, refresh, copy or alternate action |
| Selected | Selected fill with amber text or outline | Native check, current step or selected tab |
| Keyboard focus | 3px amber outline with 3px gap on the web, contrasting native focus on Tk | Visible even on a selected or primary control |
| Disabled | Rule fill and muted label | Native disabled state and a nearby prerequisite |
| Confirmed | OK green | Say what was observed |
| Unknown or stale | Muted text, warn for a blocker | Name the missing observation or recovery step |
| Error or destructive action | Danger text, matching border on alerts | Name the failure or consequence in words |

Keep body and placeholder contrast at least 4.5:1 and interactive boundaries
and focus at least 3:1 against adjacent surfaces. Keep text selection legible.
Color alone never conveys a state.

## Typography

The wordmark carries the site's Poppins Bold outlines even offline. Web text
prefers locally installed Poppins and falls back through the shared stack.
Use 15px labels and buttons, 14px helper text and 13px compact status text.
Use tabular numbers for comparable values. Reserve monospace for commands,
paths, keys, logs and literal input. Avoid all-caps instructions.

Tk uses DejaVu Sans in points, with 20pt bold headings, 18pt in the workflow
chooser, 16pt branding and 11pt body. Use DejaVu Sans Mono for literal links.
Keep default native line metrics, character coverage and text scaling.

## Layout

- Web pages share a centered shell up to 1120px wide with 16–40px side gutters.
  Keep the 180px lockup and page actions in the masthead. At 600px and below
  use the 148px lockup, wrap controls and keep the same reading order.
- **Studio** keeps five numbered steps, the build computer summary and a separate
  target computer. Collapse the three build columns at 960px and the tool and
  form grids at 760px. Preserve the processor gate and explicit disk confirmations.
- **Settings** keeps the computer name visible above five tabs. Allow long names,
  screen details and action groups to wrap. **Workers** keeps read-only counts,
  filtering, separate worker reports and verified links. Stack counts at 480px.
  Offline inventory explicitly says status is unmonitored.
- **Private desktop** uses a compact 132px lockup, connection status and paste
  controls. Reserve the remaining viewport for the remote session.
- **Home** opens at 860 × 690 with a 700 × 620 minimum. Keep 20px shell padding,
  persistent navigation, scrollable content, visible focused controls, Debian
  credit and logout. Related tools generally use 24px insets. Keep 10px between
  stacked actions and 18px horizontal by 13px vertical button padding.

## Elevation & Depth

Use one surface tone above the canvas, thin rules between related rows and
inset fields. Group related tasks in one panel. Reserve dialogs for decisions
that need an interruption. Use immediate, stable state changes without decorative
motion, gradients, floating shadows or layout shifts on focus.

## Shapes

Use the control radius for fields and buttons, the panel radius for grouped
work and dialogs, and 1px borders. Give web buttons and fields at least 44px
height. Retain native checkbox, radio, scrollbar and ttk clam geometry. Keep
large labels clickable with their controls.

## Components

**Implementation.** Load `ui.css` before local layout CSS. Use the existing
`shell`, `masthead`, `brand`, `section-nav`, `card`, `actions`, `primary`,
`btn`, `banner` and `error` patterns. See [Settings](product/settings/index.html).
Keep the default button secondary. Give each independent task one clear primary
action. Use a link for navigation and a button for a command. Label fields
outside the input. Use live status text for loading, success and failure.
Preserve visible empty states, recovery instructions and keyboard traversal.

**Navigation.** Studio uses buttons with `aria-current="step"`. A previous step
does not prove its work succeeded. Settings uses linked tab and panel IDs,
roving focus, Left/Right arrows and Home/End. Home uses real ttk buttons and
the dark bee PNG, with the selected section distinct from keyboard focus.

**Native and boot.** Reuse `apply_theme`, `Primary.TButton`, `Selected.TButton`
and `scroll_frame`. Preserve wheel and keyboard scrolling, focus reveal,
read-only link copying and the existing native runtime. Use the dark mark,
charcoal and ivory on GTK, LightDM, Plymouth and GRUB. Use amber for menu
selection where available and a high-contrast text fallback for recovery.
Keep QR codes black on white and all password, disk and recovery prompts legible.

**Vocabulary.** Use sentence case and short actions. Keep literal commands,
identifiers, API fields, confirmation strings and upstream tool names exact.

| Use | Meaning |
| --- | --- |
| Computer | The physical or virtual machine the owner names |
| Build computer / target computer | Where Studio runs / where the installer will run |
| Worker | A computer viewed in Workers. Unconfigured Tailscale peers remain devices |
| Agent Mode | Optional unattended operation. Always disclose unrestricted passwordless sudo beside enablement |
| Private desktop / virtual screen | The existing graphical session / an isolated agent display |
| Open at login | The same startup choice in Studio and Settings |

**Trust.** Keep Agent Mode distinct from standalone passwordless sudo and
unattended disk installation. Preserve opt-in defaults, authentication and
confirmations. First login proceeds through naming, local networking, Tailscale,
private desktop and tools. Preserve Skip, Finish later, resume and startup gates.
Only show a private link from a connected, fresh, accepted report. Keep transport,
process, sign-in, work and handoff evidence separate. Never infer idle or ready.

## Do's and Don'ts

- Start from this file and the shared implementation. Extend a role here and
  across affected renderers in the same change. Keep one source for web styles.
- Keep services local and assets offline. Never import a theme, font CDN, UI
  framework or private fixture to make a screen look right.
- Check the [UI review steps](docs/DEVELOPMENT.md#ui-review) before handing off.
  State which screens, widths, states and platforms were actually checked.
  Mock data, Xvfb and generated assets cannot certify installed hardware.

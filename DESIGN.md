---
name: Code Swarm OS native desktop
description: Minimal native Debian Tk desktop with large clear controls.
colors:
  canvas: "#101010"
  surface: "#1e1e1e"
  text: "#eeeeee"
  muted: "#b5b5b5"
  border: "#414141"
  focus: "#9bbcff"
  selection: "#3b4e73"
  white: "#ffffff"
  disabled-surface: "#191919"
  pressed-surface: "#404040"
  hover-surface: "#303030"
  disabled-text: "#858585"
  primary-disabled: "#555555"
  primary-pressed: "#bbbbbb"
  primary-disabled-text: "#cccccc"
  scrollbar-pressed: "#666666"
typography:
  heading:
    fontFamily: "DejaVu Sans"
    fontSize: "20pt"
    fontWeight: 700
  workflow-heading:
    fontFamily: "DejaVu Sans"
    fontSize: "18pt"
    fontWeight: 700
  brand:
    fontFamily: "DejaVu Sans"
    fontSize: "16pt"
    fontWeight: 700
  body:
    fontFamily: "DejaVu Sans"
    fontSize: "11pt"
    fontWeight: 400
  mono:
    fontFamily: "DejaVu Sans Mono"
    fontSize: "11pt"
    fontWeight: 400
spacing:
  control-gap: "10px"
  inline-gap: "12px"
  button-inline: "18px"
  shell: "20px"
  tool-shell: "24px"
components:
  button-primary:
    backgroundColor: "{colors.text}"
    textColor: "{colors.canvas}"
    typography: "{typography.body}"
    padding: "13px 18px"
  button-secondary:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    padding: "13px 18px"
  entry:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    padding: "10px"
  navigation-button:
    backgroundColor: "{colors.surface}"
    textColor: "{colors.text}"
    typography: "{typography.body}"
    padding: "13px 18px"
  status-row:
    backgroundColor: "{colors.canvas}"
    textColor: "{colors.muted}"
    typography: "{typography.body}"
---
# Design System: Code Swarm OS native desktop

## Overview

**Creative North Star: "Minimal native desktop"**

Code Swarm uses the approved T3 Code dark styling reference within a lightweight native Debian Tk desktop. Large, clear buttons and short instructions make setup and recovery approachable; the existing CodeSwarm mark remains the identity.

This records current source in `product/codeswarm_ui.py`, `product/code-swarm-home`, and the themed naming, workflow, connection, desktop-sharing and update tools. It does not assert a deployed desktop, a new ISO, real authentication, or hardware qualification. Fleet and browser remote-desktop interfaces are separate surfaces.

**Key Characteristics:**
- Near-black canvas and dark neutral controls.
- High-contrast neutral primary actions.
- Standard native controls with visible keyboard focus.
- No decorative animation or added web runtime.

## Colors

Neutral charcoal surfaces and light text follow the approved T3 reference without importing its application framework.

### Primary

The `text`/`canvas` pairing makes the primary button a light, high-contrast action. `white`, `primary-pressed`, `primary-disabled` and `primary-disabled-text` describe its native active, pressed and disabled states.

### Neutral

`canvas` is the window and frame background; `surface` is the control and entry background. `text` carries normal labels and `muted` carries supporting instructions and state descriptions. `border` separates controls. Secondary controls use `hover-surface`, `pressed-surface`, `disabled-surface` and `disabled-text` for their states.

The blue `focus` accent identifies keyboard focus; `selection` and `white` support selected text. Blue is an interaction cue rather than the primary action fill. Values are normative in the frontmatter and originate in `product/codeswarm_ui.py`.

## Typography

DejaVu Sans is the native face. Tk positive font sizes are points, not CSS pixels. The body and controls use the `body` role; Home and most tool headings use `heading`; the workflow chooser uses `workflow-heading`; the header uses `brand`. Connection-link text uses DejaVu Sans Mono. Line height and letter spacing are native toolkit defaults, with no authored scale.

The theme also declares a 24-point bold `Title.TLabel`, but the sampled tool headings use explicit fonts. That unused declaration is not promoted into a reusable display role here.

## Layout

Home opens at 860 × 690 pixels with a minimum 700 × 620. Its shell uses `shell` padding, a persistent brand/navigation header, scrollable content and a footer containing Debian attribution and logout. Home actions fill the content width with `control-gap` vertical separation; supporting paragraphs wrap. Status rows use plain labels, not dashboard cards or metrics.

Related tools generally use `tool-shell` padding; the connection tool uses 22 pixels and a shared scroll frame. Home and the connection scroll frame reveal keyboard-focused controls and support vertical wheel scrolling. These are window layouts, not web breakpoints. Other tool geometry is independently set by each script; this record does not promise all windows are responsive.

## Elevation & Depth

Flat surfaces use tonal separation and subtle native control borders. There are no authored shadows, gradients, blur layers or animation. Native pressed and active states provide immediate feedback.

## Shapes

Use the standard ttk `clam` control geometry. Buttons specify flat relief; no custom corner-radius token or pill geometry exists. Toolkit border rendering is platform-dependent and must be reviewed on Debian rather than inferred from browser previews.

## Components

### Buttons

Primary buttons use the high-contrast neutral treatment; secondary actions use the dark surface. Both use 18-pixel horizontal and 13-pixel vertical padding. Secondary hover/pressed and primary hover/pressed colors are captured in the color tokens. Disabled controls have distinct native colors. Buttons specify a two-pixel focus treatment with the `focus` color; the border changes on focus. Keep native keyboard activation.

### Inputs / Fields

Entries use dark field backgrounds, light text and caret, border separation and 10-pixel padding. Read-only fields retain normal text contrast; disabled fields use `disabled-surface`. Comboboxes use dark fields and eight-pixel padding. Focus behavior beyond the authored theme is provided by Tk; do not document an invented entry glow.

### Navigation

Home, Settings and Help are ordinary native buttons in the header, each with a seven-character width. There is no separate authored selected-page highlight. The shared theme declares notebook-tab styles, but the sampled tools do not instantiate a notebook; those declarations are not promoted as a used navigation pattern.

### Containers and status

Frames share the canvas background. Status rows pair a label with muted explanatory text. They are not raised cards.

### Setup guide and private link

Setup presents naming → Wi-Fi/Ethernet → Tailscale → private desktop → tools, one task at a time, with a large tool action and native Back/Continue/Skip/Finish later controls. Continue at the Tailscale and desktop steps requires observed connectivity or a current desktop link respectively; Skip this step remains available for local use. Advancing saves guide progress, not proof of sign-in or a successful remote session. Finish later preserves unfinished progress. Tool autostart is deferred until the guide is completed or its remaining steps skipped; manual tool launch remains available.

The private desktop step displays a read-only link field and a Copy desktop link action. The link appears only with connected Tailscale and a service report less than 90 seconds old containing an accepted private HTTPS address. Supporting copy asks the owner to open and test it from their main computer. A running desktop service does not establish a successful connection. The tools step explains the remote desktop's Paste text → Type into field action for long passwords.

### Scrollbars

Vertical scrollbars share the dark theme: `border` thumb and edge colors, `canvas` trough, and `text` arrows. The active thumb uses `primary-disabled`; the pressed thumb uses `scrollbar-pressed`. These are immediate native state changes, with no animation.

### Identity

Home uses the existing `brand/code-swarm-mark-dark.png`, subsampled by two in Tk, and applies it as the window icon. Keep that asset rather than recreating it with text or a glyph.

`scripts/configure-branding.py` extends the existing mark and dark neutral identity into graphical installer GTK inputs, the CodeSwarm/Debian banner, GRUB, Plymouth and the LightDM greeter. These source assets establish intended continuity, not accepted installed rendering. Fresh ISO boot/install review, Plymouth prompt behavior, installed greeter review and physical hardware qualification remain pending; the native source/Xvfb review does not approve those surfaces.

The sidecar's HTML/CSS examples are isolated visual translations for the design panel, not product components or a proposal to migrate Tk to the web. Native rendering remains authoritative.

## Do's and Don'ts

### Do:
- Do reuse `apply_theme` and standard Tk/ttk controls.
- Do retain the existing mark from `brand/code-swarm-mark-dark.png`.
- Do keep instructions short and setup skippable and resumable.
- Do distinguish service state from sign-in, connection verification and active work.
- Do preserve keyboard traversal and reveal focused controls in scrollable content.

### Don't:
- Don't add a web framework or browser runtime to the native shell.
- Don't add decorative animation.
- Don't replace the existing logo.
- Don't imply verified authentication or readiness from a running service.
- Don't treat this source design record as installer, deployment or hardware acceptance.

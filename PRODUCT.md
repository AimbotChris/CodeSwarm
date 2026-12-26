# Code Swarm OS

<!-- impeccable:product-schema 1 -->

## Platform

Linux desktop (Debian 13 amd64, Xorg/Openbox, Python Tk). This native desktop is outside Impeccable's web/iOS/Android platform taxonomy; it must not be treated as a website or mobile app. The fleet and remote desktop interfaces are separate browser surfaces.

## Users

Owners who set up a coding worker once and mostly control it remotely afterward. Confirmed by the owner on 2026-11-03. Local use remains available for setup, sign-in, and recovery.

## Product Purpose

Turn a computer into an approachable coding workstation with installed tools, owner-controlled private remote access, and explicit maintenance actions. Reduce setup roadblocks without concealing failures or bypassing authentication.

## Operating Context

First login should offer a short guided setup for naming, Wi-Fi or Ethernet, Tailscale, private desktop access, and then tools, with optional steps skippable. Tool autostart waits until the guide is finished or skipped. Subsequent visits should prioritize worker status and common recovery actions.

## Capabilities and Constraints

- Existing tools cover computer naming, workflow selection, Tailscale connection, private desktop setup, T3 pairing, updates, and diagnostics.
- Keep the lightweight Python standard-library Tk foundation; no browser runtime or web framework is required for the local shell.
- Remote access requires owner approval, stays private, and must not imply provider authentication or job readiness from a running process.
- Preserve password authentication, encrypted keyrings, explicit disk selection and destructive installation confirmations.
- OTA package tooling exists; production update hosting and signing remain open decisions.
- Source tests, VM boot, real authentication, and hardware qualification are distinct evidence levels.

## Brand Commitments

Code Swarm OS; retain the existing mark in `brand/`. The requested desktop is clean, minimal, lightweight, dark mode, and easy to use. T3 Code colors and styling are the approved reference, with large clear buttons and short instructions. Installer branding should create continuity with the desktop while acknowledging the Debian foundation.

## Evidence on Hand

`README.md`, `docs/STATUS.md`, `docs/DEVELOPMENT.md`, the installed tools in `product/`, installer inputs in `config/installer-only/`, and existing brand assets. No invented readiness, deployment, authentication, or performance claims.

## Product Principles

- Guide initial setup; keep routine visits quiet.
- Make the next useful action clear.
- Optional setup can be skipped and resumed.
- Expose accurate states and useful recovery without requiring terminal knowledge.
- Keep advanced diagnostics available without competing with daily actions.

---
name: handheld-version-in-footer
description: "The app footer shows version and build date (v2.14 / 2026-11-24); support asks for a screenshot of it before any bug triage."
metadata:
  node_type: memory
  type: reference
---

Every handheld screen has a small footer: version, build date and the last sync time, for example 'v2.14 2026-11-24 sync 08:12'. The build date is injected by scripts/build_handheld.sh from git. Support's first question to a driver is for a screenshot of that footer, because the two-versions-live situation after each update window makes many reports version-specific. If you add a screen, include the footer component from handheld/ui/footer.py; a test walks the screen registry and fails if one lacks it.

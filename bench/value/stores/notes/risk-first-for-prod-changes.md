---
name: risk-first-for-prod-changes
description: "For anything that touches a depot host, state the blast radius and rollback before the change itself."
metadata:
  node_type: memory
  type: feedback
---

Before proposing any change that runs on a depot host, say what can break and how to undo it, then the change.
**Why:** the user approves from the incident channel on a phone and wants the downside visible without scrolling; in April 2026 a one-line cron edit was approved without the rollback and cost an evening.
**How to apply:** two lines at the top: "Affects: ..." and "Undo: ...". Then the diff.

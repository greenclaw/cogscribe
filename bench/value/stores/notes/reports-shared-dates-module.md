---
name: reports-shared-dates-module
description: "All report scripts import week and month boundaries from tools/reports/dates.py; do not recompute them with timedelta inline."
metadata:
  node_type: memory
  type: reference
---

tools/reports/dates.py exposes week_bounds(d), month_bounds(d) and previous_month(d). Weeks start on Monday and bounds are returned as half-open date pairs (start inclusive, end exclusive). Before this module existed, three scripts disagreed about whether Sunday belonged to the closing week, and a quarter-end total was off by one day in the March 2026 review. Every report script now takes an optional --today argument that feeds these helpers, which also makes tests deterministic without patching the clock.

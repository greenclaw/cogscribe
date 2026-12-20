---
name: payouts-gbp-rate-snapshot
description: "Payouts in GBP convert at the rates_snapshot taken Wednesday 12:00 UTC, not at the live rate on payout day."
metadata:
  node_type: memory
  type: feedback
---

Partners paid in GBP see the conversion from `rates_snapshot` taken Wednesday 12:00 UTC.

**Why:** a live rate on Thursday made two partners' totals differ from the statements sent Wednesday, and finance spent a day reconciling in 2026-10.

**How to apply:** payouts must read the snapshot id from the statement record. Never call the rates API from `payouts/run.py` directly.

---
name: payout-dispute-hold
description: "A payout line under dispute is moved to payout_holds and excluded from the run; it is paid in full after resolution."
metadata:
  node_type: memory
  type: project
---

When a partner disputes a statement line, `payouts/hold.py` moves it to `payout_holds` and leaves it out of the next run.

**Why:** netting a disputed amount in 2026-08 left a partner with a negative balance and a rollover chain that took three cycles to untangle.

**How to apply:** partners receive a notice with the held amount; finance releases the hold with `payouts hold release <id>`. Never edit the original line.

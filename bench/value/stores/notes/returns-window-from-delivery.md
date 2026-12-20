---
name: returns-window-from-delivery
description: "The 14-day returns window is measured from the carrier's delivery scan, not the order date."
metadata:
  node_type: memory
  type: feedback
---

The returns portal accepts requests for 14 days after delivery.

**Why:** customers on slow carriers were blocked before parcels arrived; support escalated 31 cases in 2026-03.

**How to apply:** `returns/sync.py` reads `delivered_at` from carrier events. If the event is missing, fall back to the last scan plus 3 days and flag `delivered_estimated=1`; never fall back to the order date.

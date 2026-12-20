---
name: carrier-invoice-reconciliation-tolerance
description: "Carrier invoice lines match our records within 0.05 EUR; anything bigger is a dispute row, not a rounding tweak."
metadata:
  node_type: memory
  type: feedback
---

`billing/carrier_recon.py` matches carrier invoice lines to our shipment cost within 0.05 EUR.

**Why:** loosening it to 0.50 in 2026-06 hid a systematic Norvik band error for a month, about 700 EUR in total.

**How to apply:** treat every unmatched line as a dispute row in `carrier_cases`. Do not widen the tolerance to clear a report, and do not round invoice amounts before the match.

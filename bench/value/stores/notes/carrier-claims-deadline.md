---
name: carrier-claims-deadline
description: "Lost or damaged parcel claims must reach Norvik and Brisa within 21 days of the last event; Kestrel allows 30."
metadata:
  node_type: memory
  type: feedback
---

Claim deadlines differ per carrier: Norvik and Brisa 21 days from the last tracking event, Kestrel 30.

**Why:** in 2026-05 we lost 11 claims worth about 900 EUR by filing at day 24 on a Brisa case.

**How to apply:** `reports/claims_due.py` lists parcels in the final 5 days of the window every morning; work that list first and attach the proof of dispatch scan.

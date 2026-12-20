---
name: returns-damage-photo-requirement
description: "Returns for damage need 2 photos uploaded before a label is issued; ops refused to waive it after a 2026-07 fraud pattern."
metadata:
  node_type: memory
  type: feedback
---

The returns portal requires two photos for any 'damaged in transit' return before issuing a label.

**Why:** in 2026-07 a group of accounts claimed 19 damaged items with no photos, and carrier claims rejected them all; ops then made photos mandatory.

**How to apply:** do not add a bypass flag to `returns/portal.py` for support convenience; support can attach photos on the customer's behalf after an email exchange.

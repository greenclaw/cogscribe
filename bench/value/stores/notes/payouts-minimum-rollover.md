---
name: payouts-minimum-rollover
description: "Payouts below 25.00 roll into the next cycle; after three rollovers the amount is paid regardless of size."
metadata:
  node_type: memory
  type: reference
---

Partner balances under 25.00 are not paid; they roll to the next Thursday. After three consecutive rollovers (`rollover_count` in `payouts/ledger.sqlite`) the balance is paid whatever the size, so partners are never owed money for more than a month. Finance eats the bank fee for these small transfers. The 25.00 threshold was raised from 10.00 in 2026-09 after fees on tiny transfers hit 6% of volume.

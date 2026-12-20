---
name: data-quality-order-value-outliers
description: "Parcels with declared value above 2,500 EUR are held for a manual check, since the shop's largest legitimate item is 1,890 EUR."
metadata:
  node_type: memory
  type: reference
---

`dq/checks/value.py` holds any parcel with a declared value over 2,500 EUR. The limit sits above the most expensive catalogue item, the 1,890 EUR espresso machine, so a hit is almost always a typo in cents versus euros: one partner sent 189000 for 1,890.00 in 2026-06. Insurance also changes above 2,500 with Norvik. Held rows list in `ops/held.csv` with the reason `value_high`.

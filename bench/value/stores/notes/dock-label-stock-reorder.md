---
name: dock-label-stock-reorder
description: "Reorder 4x6 label rolls when fewer than 40 remain; the supplier needs 6 working days, and a stock-out stops two docks."
metadata:
  node_type: memory
  type: reference
---

Labels come on rolls of 500 from Printwell Supplies (orders@printwell.example.com). The docks use about 9 rolls a day at peak. Reorder when stock falls below 40 rolls; delivery takes six working days, and a stock-out in 2026-11 stopped docks 2 and 3 for half a shift. The stock count lives in `ops/stock.csv` and is updated by hand by the shift lead on Mondays; no automation exists, and the number is often a day stale.

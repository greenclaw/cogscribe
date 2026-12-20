---
name: returns-restock-grades
description: "Returned items are graded A, B or C; B goes to the outlet partner on Tuesday pickups, C is written off."
metadata:
  node_type: memory
  type: project
---

Returns inspection assigns a grade at the bench.

**Why:** since 2026-04 grade B items (opened, complete) go to the outlet partner instead of being discounted in our own shop, which freed 3 shelf bays.

**How to apply:** the outlet van collects Tuesdays at 10:00; export the B list with `returns/export_outlet.py` on Monday evening. Grade C is written off in the ledger the same day, and never goes back into stock even if the customer disputes it.

---
name: stock-valuation-bankers-rounding
description: "The internal stock valuation report rounds half to even at the accountant's wish, so month-end totals match her ledger."
metadata:
  node_type: memory
  type: reference
---

The internal stock valuation report (tools/stock/valuation.py) rounds each value to cents with round-half-even, because the accountant, Dara, books the valuation that way and compares to the cent. This is only for the valuation sheet used inside the company. Dara wants it unchanged even though differences are at most a cent per line. Tests in tests/stock/test_valuation.py include her ledger's tricky 0.125 and 0.135 cases.

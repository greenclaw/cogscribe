---
name: payout-statement-pdf-footer
description: "Payout statement PDFs carry the footer id STMT-<period>-<partner>; finance uses it to match bank lines, so do not reword it."
metadata:
  node_type: memory
  type: reference
---

Each payout statement PDF ends with a footer line `STMT-2026W50-<partner code>` containing the period label and the partner code. Finance matches bank transfer references to that string with a lookup, so a rewrite of the footer breaks reconciliation without any error. The period label uses ISO weeks for the weekly partners and `2026M11` for the monthly ones. It is built in `payouts/statement.py::footer_id()` and covered by a unit test in `tests/test_statement_footer.py`.

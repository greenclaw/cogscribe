---
name: accountant-export-semicolons-bom
description: "The month-end accountant extract uses semicolon separators and a UTF-8 BOM so the accountant's Excel opens it correctly."
metadata:
  node_type: memory
  type: reference
---

The month-end extract for the external accountant (billing-kit `accountant` command) is written with semicolons as separators and a UTF-8 byte-order mark at the start. Her Excel is set to Portuguese regional settings, where a comma is the decimal mark, and without the BOM accented customer names turn into garbage. Decimal values in it use a comma. Do not copy this layout to machine-read exports, which stay on the plain comma format.

---
name: old-exporter-sorted-by-customer
description: "The removed export-legacy tool listed monthly rows by customer name, then date; it was deleted in 2026-01 and its output is not comparable."
metadata:
  node_type: memory
  type: reference
---

The removed export-legacy tool, deleted in 2026-01, listed the monthly rows grouped by customer name and then by date, because the accountant read them per customer. Its files in the archive therefore have a different row order than anything produced today, which matters when diffing an old month against a new one. Compare after sorting both sides on the same keys; do not try to mimic the old order.

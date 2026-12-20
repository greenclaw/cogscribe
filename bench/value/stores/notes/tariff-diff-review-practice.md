---
name: tariff-diff-review-practice
description: "After reload.sh, check the diff for the three biggest zones per carrier by hand; a typo in one cell moved all zone 3 prices in 2026-10."
metadata:
  node_type: memory
  type: feedback
---

`tools/tariffs/reload.sh` prints a diff and passes anything under its 12% limit.

**Why:** a one-digit typo in the Norvik zone 3 row in 2026-10 raised the price by 9% and passed the limit; it ran for four days and cost about 220 EUR in lost orders.

**How to apply:** after the reload, open the diff for the three zones with the most parcels per carrier and read each row against the PDF sheet from the carrier.

---
name: kestrel-reprint-limit
description: "Kestrel voids a label after the third reprint within a day; use labels reprint --cached for physical reprints."
metadata:
  node_type: memory
  type: reference
---

Asking the Kestrel API for the same label more than three times in a calendar day voids the shipment and charges a cancellation fee of 0.90 EUR. Jammed printers at dock 1 triggered this twice in 2026-09. `labels reprint --cached` re-sends the stored ZPL to the printer without calling Kestrel. The cache is kept 30 days in `labels/cache/`; if the file is gone, regenerate once and tell the carrier desk.

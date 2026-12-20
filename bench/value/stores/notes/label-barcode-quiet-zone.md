---
name: label-barcode-quiet-zone
description: "Norvik Code128 barcodes need a 10 mm quiet zone each side; the narrow template left 6 mm and scanners misread 3% of labels."
metadata:
  node_type: memory
  type: reference
---

The narrow label template used for small parcels had only 6 mm margin either side of the Code128 barcode. Norvik's sorting machines misread about 3% of those labels in 2026-08. The template `labels/templates/narrow.zpl` now shifts the barcode and shrinks the module width from 3 to 2 dots to keep 10 mm free each side. Check any new template with the Norvik test scanner at the returns bench before shipping it to the docks.

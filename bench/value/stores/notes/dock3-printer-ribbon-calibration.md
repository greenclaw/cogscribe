---
name: dock3-printer-ribbon-calibration
description: "Dock 3's Tern TP-420 label printer drifts about 2 mm after a ribbon change until calibrated; run the calibrate script."
metadata:
  node_type: memory
  type: project
---

Dock 3's Tern TP-420 printer shifts the print area roughly 2 mm down after each ribbon change, clipping the bottom barcode digits so carrier scanners misread them.

**Why:** the sensor learns the gap on power-up, not on ribbon swap; found 2026-07 after 140 mis-scanned parcels.

**How to apply:** after a ribbon swap run `scripts/printers/calibrate.sh dock3` and print one test label from `labels/test_label.zpl` before releasing the queue.

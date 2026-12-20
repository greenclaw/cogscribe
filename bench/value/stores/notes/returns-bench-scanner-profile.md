---
name: returns-bench-scanner-profile
description: "The returns bench scanner is configured to send a Tab after each barcode so the grading form moves to the next field."
metadata:
  node_type: memory
  type: reference
---

The scanner at the returns bench is a corded model set to append a Tab keystroke after every barcode. The grading form relies on it to advance from the RMA field to the item field. After a firmware update in 2026-08 the profile reset to Enter and operators scanned items into the wrong box for two shifts. The programming sheet is taped under the bench; scan the 'Suffix: Tab' code from it to restore. A spare scanner in the cabinet already has the profile.

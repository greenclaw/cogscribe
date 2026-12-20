---
name: labelspool-bare-lf
description: "Files written to the label printer spool (labelspool, *.zpl) must use bare LF; a CR makes the printer emit a blank label."
metadata:
  node_type: memory
  type: reference
---

The label printer spool directory (/var/spool/ph/labels, written by tools/labelspool) takes ZPL files with bare LF line endings. The printers' firmware treats a carriage return as an extra command separator and ejects one blank label per line that has it. Tobias's converter strips CR before writing, and the test `test_labelspool_no_cr` guards it. Do not reuse this converter for other exports; it also removes trailing spaces, which would damage free-text fields.

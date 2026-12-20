---
name: pallet-ids-prefix-counter
description: "Pallet ids look like PL-LIS-004217: the PL prefix, a depot code and a six-digit counter issued by the dock tablet app."
metadata:
  node_type: memory
  type: reference
---

A pallet id is PL-<depot code>-<six-digit counter>, for example PL-LIS-004217. The counter belongs to the depot and is issued by the dock tablet app when the pallet is opened; the counter resets to 000001 on 1 January. The pallet id is printed in human-readable form on the pallet label and is never reused within a year. The parser in tools/dock/ids.py checks the shape with one regular expression.

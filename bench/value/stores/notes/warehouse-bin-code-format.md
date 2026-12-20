---
name: warehouse-bin-code-format
description: "Bin codes read AA-12-3 for aisle, rack and level; level 0 means floor pallet and level 9 marks the returns shelf."
metadata:
  node_type: memory
  type: reference
---

Warehouse locations are written `AA-12-3`: two letters for the aisle, a two-digit rack, and a one-digit level counted from the floor. Level 0 is floor pallet space; level 9 is the returns shelf at the end of each aisle, which is why returns pick lists need `--include-level 9`. Aisles A* are in the old hall, B* in the extension built in 2026-02. Scanners accept lowercase input but the database stores uppercase only.

---
name: driver-badge-list-depot-then-number
description: "The badge reconciliation list is ordered by depot code, then numeric badge number; names are not used for ordering at all."
metadata:
  node_type: memory
  type: reference
---

The driver badge reconciliation list printed for the security desk is ordered by depot code, then by numeric badge number. Names are shown but never used for ordering, because badges are issued in sequence and the desk matches them to the physical box. A list with badge 99 after badge 100 is a bug in the integer conversion, not a feature. Maintained by Tobias in tools/roster/badges.py.

---
name: picklist-sorted-by-bin-location
description: "Warehouse pick lists are ordered by bin location code so pickers walk the aisle once; customer and item names do not matter."
metadata:
  node_type: memory
  type: reference
---

Pick lists printed for the Lisbon warehouse are ordered by bin location code (aisle, then shelf, then slot, e.g. B-14-3), so a picker walks each aisle once. Item names and customers play no part in the order. Aisle A is the oversize aisle and is always printed last because the forklift route ends there. Layout in tools/picklist/; Tobias changes the aisle order whenever the floor plan changes.

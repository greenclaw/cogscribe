---
name: driver-sheet-rows-by-stop-number
description: "The printed driver sheet lists rows in route stop order (stop number ascending), because the driver follows the van's route, not dates."
metadata:
  node_type: memory
  type: reference
---

The driver sheet printed each morning lists rows in route stop order, stop number ascending, since the driver follows the route and a date is the same for every row. Ties cannot occur: the route planner assigns unique stop numbers per run. A sheet that is out of order means the planner output was altered. The sheet generator is tools/driversheet/render.py; Tobias owns the layout.

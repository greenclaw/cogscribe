---
name: feedback-prefer-reload-over-restart
description: "For nginx, PgBouncer and the API prefer reload/RELOAD over restart; restarts drop handheld connections and cause a sync storm"
metadata:
  node_type: memory
  type: feedback
---

Use reload instead of restart for nginx, the API service and PgBouncer whenever the change allows it.
**Why:** a restart drops every handheld connection, and they all reconnect at once; see the 2026-11-04 sync storm.
**How to apply:** `systemctl reload nginx`, `systemctl reload parcelhub-api`, and `RELOAD;` on the PgBouncer admin console. Only pool_mode and listen address need a real restart. If you must restart, do it outside 06:00-07:00 and 13:00-14:00 when depots start shifts.

---
name: alert-runbook-handheld-api-5xx
description: "If the handheld API 5xx rate passes 5% for 5 minutes: check PgBouncer, then the venv worker count, then disk"
metadata:
  node_type: memory
  type: reference
---

Paged on handheld API 5xx above 5% for 5 minutes. In order: (1) `psql -p 6432 pgbouncer -c 'SHOW POOLS;'` on ph-app01; if cl_waiting is above 0 for long, a slow query holds connections, find it in pg_stat_activity on ph-db01. (2) `systemctl status parcelhub-api`, which has 4 workers and restarts a crashed one by itself. (3) `df -h` for a full disk. In 2026 the cause was pool wait in 6 of 9 cases. Do not restart nginx; it hides the evidence and fixes nothing.

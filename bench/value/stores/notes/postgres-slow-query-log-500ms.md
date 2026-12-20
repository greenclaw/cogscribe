---
name: postgres-slow-query-log-500ms
description: "log_min_duration_statement is 500 ms on ph-db01; the log is rotated weekly and pgbadger runs Monday 06:00"
metadata:
  node_type: memory
  type: reference
---

ph-db01 logs every statement over 500 ms (log_min_duration_statement = 500). The log rotates weekly, and pgbadger produces an HTML report each Monday at 06:00 into /srv/reports/pgbadger on ph-db01, served only over the VPN. The on-call engineer skims it on Monday; anything appearing in the top five two weeks running gets a ticket. Setting the threshold to 100 ms was tried in 2026-07 and produced 3 GB of log a day, mostly the health check, so it went back.

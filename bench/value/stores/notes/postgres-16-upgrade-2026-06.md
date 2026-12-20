---
name: postgres-16-upgrade-2026-06
description: "ph-db01 moved from Postgres 14 to 16 on Saturday 2026-06-13 using pg_upgrade --link; downtime 11 minutes"
metadata:
  node_type: memory
  type: reference
---

ph-db01 was upgraded from Postgres 14 to 16 on Saturday 2026-06-13 with `pg_upgrade --link`. Downtime was 11 minutes. The old 14 data directory was kept in /var/lib/postgresql/14.bak until 2026-06-27 as the rollback path, then removed. After the upgrade, run ANALYZE on all databases; skipping it made the first morning's report query 30 times slower. Extensions were reinstalled from packages for 16 before the upgrade; pg_trgm was the one that needed a manual update.

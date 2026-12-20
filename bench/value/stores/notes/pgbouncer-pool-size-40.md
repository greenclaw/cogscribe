---
name: pgbouncer-pool-size-40
description: "PgBouncer on ph-app01 is set to 40 server connections; Postgres max_connections is 100, leaving room for admin and dump"
metadata:
  node_type: memory
  type: reference
---

PgBouncer on ph-app01 runs in transaction mode with default_pool_size = 40. Postgres max_connections on ph-db01 is 100: 40 for the pool, 10 for superuser and admin, the rest left for pg_dump and one-off scripts that connect directly. In 2026-05 someone raised the pool to 80 to cure timeouts, and the dump then failed with 'too many clients'. Timeouts were really a slow report query. If the pool is saturated, look at pg_stat_activity before changing numbers.

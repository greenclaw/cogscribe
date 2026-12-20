---
name: vacuum-autovacuum-events-table
description: "The scan_events table has autovacuum_vacuum_scale_factor 0.02 per table; defaults left it bloated to 11 GB"
metadata:
  node_type: memory
  type: reference
---

The handheld scan_events table takes about 400k inserts a day and heavy deletes from the weekly purge. With default autovacuum settings it bloated to 11 GB in 2026-08. In 2026-09 we set autovacuum_vacuum_scale_factor = 0.02 and autovacuum_vacuum_cost_limit = 1000 on that table only (ALTER TABLE ... SET), and pg_repack brought it back to about 3 GB. Do not change the global defaults for this; other tables are fine. Check bloat with the query in ops/sql/bloat.sql.

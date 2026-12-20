---
name: postgres-extensions-installed
description: "ph-db01 has pg_trgm, pgcrypto, pg_stat_statements and pg_repack; adding another needs a package on the host and a note in docs/ops/db.md"
metadata:
  node_type: memory
  type: reference
---

Extensions in the production database: pg_trgm (fuzzy address search, GIN index on recipients.address), pgcrypto (hashing of handheld tokens), pg_stat_statements (reset on the first of each month by cron) and pg_repack (only used manually). Anything else needs the package installed on ph-db01 first, then CREATE EXTENSION by ph_admin, then a line in docs/ops/db.md. Extensions are not part of the dump's role setup, so the restore drill creates them before loading data; forgetting it gives confusing 'type does not exist' errors.

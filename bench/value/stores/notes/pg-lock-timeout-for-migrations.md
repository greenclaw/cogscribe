---
name: pg-lock-timeout-for-migrations
description: "Run schema changes with SET lock_timeout = '3s' and retry; an ALTER TABLE waiting on a lock queued every handheld query behind it"
metadata:
  node_type: memory
  type: feedback
---

Start every schema migration with `SET lock_timeout = '3s';` and retry on failure.
**Why:** on 2026-07-14 an ALTER TABLE on scan_events waited behind a long report query, and every handheld query that came after it queued behind the ALTER; the API stalled for 90 seconds.
**How to apply:** run migrations through ops/bin/migrate, which sets the timeout and retries 5 times with a pause. Check for long-running queries in pg_stat_activity first, and pick a time outside depot shifts.

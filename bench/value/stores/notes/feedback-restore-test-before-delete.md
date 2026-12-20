---
name: feedback-restore-test-before-delete
description: "Before any destructive SQL on production, take a table-level dump and open it; do not trust the nightly"
metadata:
  node_type: memory
  type: feedback
---

Before a destructive statement on production, dump the affected table and look at the file.
**Why:** on 2026-10-05 a purge of old returns removed 12,000 rows too many because the date filter had a timezone slip; the nightly dump was 20 hours old and missed that morning's returns.
**How to apply:** `pg_dump -t <table> -Fc -f /srv/scratch/<table>-before.dump`, check it is not zero bytes, run the delete inside BEGIN with a row-count check, and COMMIT only if the count matches what you expected.

---
name: worker-sqlite-wal
description: "The queue worker opens its sqlite file with journal_mode=WAL and busy_timeout=5000; the admin script must use the same settings."
metadata:
  node_type: memory
  type: reference
---

worker/db.py sets PRAGMA journal_mode=WAL, synchronous=NORMAL and busy_timeout=5000 on every connection. With the default rollback journal, running ph-queue-admin while the worker wrote produced 'database is locked' errors in the admin tool in May 2026. WAL lets readers proceed during a write. Remember that the -wal and -shm files must be copied together with the main file when taking a backup; scripts/backup_queue.sh uses sqlite3 .backup instead, which avoids the issue.

---
name: rollback-log-appends-every-time
description: "Each run of rollback.sh appends a line to rollback.log, even for the same release twice, because attempts must be countable."
metadata:
  node_type: memory
  type: reference
---

rollback.sh appends one line to /var/log/ph/rollback.log on every run: timestamp, host, release, who. Running it twice for the same release gives two lines, and that is wanted; Priya counts attempts when reviewing a bad release. Never dedupe the log or edit it by hand. A line ending with `FAILED` means the symlink switch did not complete and the host needs a look.

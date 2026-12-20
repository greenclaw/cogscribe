---
name: ph-bk01-restore-permissions-gotcha
description: "Dumps restored from ph-bk01 arrive owned by root; chown to postgres before pg_restore or it fails with a permission error"
metadata:
  node_type: memory
  type: reference
---

Dump files on ph-bk01 are root-owned, mode 0600, because the backup job runs as root. After copying one to ph-db01 for a restore, run `chown postgres:postgres` on it, or pg_restore as the postgres user fails with a plain 'permission denied' that looks like a database problem. Also check free space in /srv/scratch on ph-db01 first: a restore needs the dump size plus roughly three times that in database files. The 2026-09-18 drill lost ten minutes to the ownership problem.

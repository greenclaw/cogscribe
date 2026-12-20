---
name: backup-config-files-etc-snapshot
description: "A nightly tar of /etc and /opt/parcelhub/compose from ph-app01 and ph-db01 lands on ph-bk01 at 03:50, 30 copies"
metadata:
  node_type: memory
  type: reference
---

Besides database dumps, ph-bk01 pulls a nightly tarball of /etc and /opt/parcelhub/compose from both ph-app01 and ph-db01 at 03:50, keeping 30. Files are named <host>-YYYYMMDD.tar.gz in /srv/etc. They are small (about 2 MB) and have repeatedly answered 'what did someone change on the host?': extract two days and diff. They contain no application secrets, but pg_hba.conf is included, so treat them as internal. The pull runs from ph-bk01's own cron, so a dead app host does not stop its backup.

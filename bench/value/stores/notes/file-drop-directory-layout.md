---
name: file-drop-directory-layout
description: "Partner files arrive at /srv/drops/<partner>/in/, files ending .part are ignored, and processed files are kept 14 days in done/."
metadata:
  node_type: memory
  type: reference
---

Every partner drops files by SFTP into `/srv/drops/<partner>/in/`. The poller skips names ending `.part` because partners upload under that name and rename on completion. After a successful ingest the file moves to `done/` and a cleanup cron deletes it after 14 days; failures go to `rejected/` and stay until someone looks. A rejected file stays silent: check `ls /srv/drops/*/rejected/` on Monday mornings.

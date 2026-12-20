---
name: file-drop-ownership-permissions
description: "Partner drop folders must be group-writable by sftpusers or the poller cannot move files; a new partner caused this in 2026-09."
metadata:
  node_type: memory
  type: project
---

New partner drop folders are created by `scripts/new_partner_drop.sh` with group `sftpusers` and mode 2775.

**Why:** a folder made by hand in 2026-09 had mode 755 and the poller could read but not move files, so they were re-ingested every five minutes for a day.

**How to apply:** always use the script; to check, `ls -ld /srv/drops/<partner>/in` must show the setgid bit (s in group position).

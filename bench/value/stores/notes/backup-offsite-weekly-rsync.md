---
name: backup-offsite-weekly-rsync
description: "A weekly rsync of /srv/dumps from ph-bk01 to the rented storage box runs Sunday 05:30; only the newest 4 dumps go"
metadata:
  node_type: memory
  type: reference
---

ph-bk01 pushes the four newest dumps from /srv/dumps to rented storage at storage.example.com every Sunday at 05:30, via rsync over ssh with --bwlimit=20000 (20 MB/s) so the office line stays usable. The offsite copy is encrypted with age before leaving the host; the private key is on paper in the office safe, not on any server. Since 2026-03 a marker file is written after success and the 'Cron freshness' dashboard alerts if it is older than 8 days.

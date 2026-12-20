---
name: monitoring-disk-alert-thresholds
description: "Disk alerts fire at 80% warn and 92% page; ph-bk01 uses higher thresholds because it is meant to stay full"
metadata:
  node_type: memory
  type: reference
---

Disk usage alerts fire at 80% (warning, chat only) and 92% (page) on every host. ph-bk01 is the exception: 88% and 96%, because the backup volume is meant to run near full and rotate by age. The thresholds live in monitoring/rules/disk.yml. When a page fires on ph-app01, the usual culprit is /var/log/nginx, which logrotate keeps for 30 days; dropping to 14 days frees about 6 GB if needed in a hurry.

---
name: cron-job-list-ph-app01-overview
description: "A one-screen summary of what runs when on ph-app01: feed pull, stock sync, consolidation, reports, backups of config"
metadata:
  node_type: memory
  type: reference
---

Times are UTC on ph-app01. Feed pull 02:10. Consolidation 02:40, usually done by 03:05. Stock sync every hour at :05. Morning reports 06:30. Carrier rates refresh Mondays 04:15. Invoice mailing on the 1st at 07:00. Log rotation hourly at :17. The config snapshot is pulled by ph-bk01 at 03:50. The authoritative list is ops/crontab.ph-app01; this note only helps you spot clashes. The window 02:00-03:30 is the one to leave alone, and the 01:30 database dump runs on ph-db01, not here.

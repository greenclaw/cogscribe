---
name: feedback-no-restart-during-batch
description: "Do not restart cron-driven services between 02:00 and 03:30; the nightly batch window has no resume logic"
metadata:
  node_type: memory
  type: feedback
---

Do not restart ph-app01 services between 02:00 and 03:30.
**Why:** on 2026-04-22 a restart at 02:40 killed the nightly consolidation half-way and the morning reports ran on partial data; nobody noticed until a customer asked about missing parcels.
**How to apply:** if a restart is unavoidable in that window, first comment out the cron entries with `crontab -e`, wait for running jobs (`pgrep -af parcelhub`), restart, then restore the entries and tell the on-call channel.

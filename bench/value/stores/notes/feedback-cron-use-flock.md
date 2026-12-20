---
name: feedback-cron-use-flock
description: "Every cron entry on ph-app01 starts with flock -n on its own lock file so a slow run is not doubled"
metadata:
  node_type: memory
  type: feedback
---

Wrap every cron entry on ph-app01 in `/usr/bin/flock -n /run/lock/<job>.lock`.
**Why:** on 2026-02-26 the hourly stock sync ran long, the next one started on top of it, and the two fought over rows in the same table for 40 minutes.
**How to apply:** when adding a crontab line, copy the pattern from an existing one, use a lock name equal to the job name, and send output to /var/log/parcelhub/cron.log with `>>`. flock -n just skips the overlapping run; that is the intended behaviour.

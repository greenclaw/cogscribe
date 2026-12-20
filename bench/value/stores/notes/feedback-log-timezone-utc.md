---
name: feedback-log-timezone-utc
description: "Hosts and cron run in UTC while the depots are on local time; always state the zone when quoting a time"
metadata:
  node_type: memory
  type: feedback
---

State the zone whenever you give a time for an ops event. Hosts and cron run in UTC; depot staff and managers think in local time, one or two hours ahead depending on the season.
**Why:** on 2026-03-29, when clocks changed, a 'run at 02:30' request was read as local time and the job was scheduled an hour off; the first depot report went out empty.
**How to apply:** write '02:10 UTC' in crontab comments, notes and announcements. Do not change the host timezone to match.

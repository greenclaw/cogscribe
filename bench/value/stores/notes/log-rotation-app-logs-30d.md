---
name: log-rotation-app-logs-30d
description: "App logs under /var/log/parcelhub rotate daily, compressed, 30 days; nginx the same; journald capped at 1 GB"
metadata:
  node_type: memory
  type: reference
---

Logs under /var/log/parcelhub/ are rotated daily by /etc/logrotate.d/parcelhub, compressed with a one-day delay, kept 30 days. nginx follows the same policy. journald is capped at 1 GB (SystemMaxUse in /etc/systemd/journald.conf). The cron wrapper writes to cron.log, which is the only file that is not rotated daily but weekly, as it is tiny. For anything older than 30 days there is nothing on the host; ask whether ph-bk01 has the weekly tarball of /var/log, which it keeps for 6 months.

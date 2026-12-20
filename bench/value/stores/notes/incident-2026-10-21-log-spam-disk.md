---
name: incident-2026-10-21-log-spam-disk
description: "On 2026-10-21 a debug flag left on in the feed tool wrote 38 GB of logs in one night and paged at 03:12"
metadata:
  node_type: memory
  type: project
---

On 2026-10-21 the disk alert paged at 03:12. The order-feed tool had been deployed the previous afternoon with LOG_LEVEL=debug set in the cron environment for a test, and it wrote 38 GB overnight.
**Why:** logrotate only rotates daily, with no size trigger.
**How to apply:** /etc/logrotate.d/parcelhub now has `maxsize 500M`, and logrotate is invoked hourly. Before ending a debugging deploy, grep the crontab for LOG_LEVEL and remove it.

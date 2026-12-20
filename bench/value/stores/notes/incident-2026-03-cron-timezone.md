---
name: incident-2026-03-cron-timezone
description: "On 2026-03-09 all depot printers printed old manifests because cron ran in UTC; fix was an explicit TZ in the crontab."
metadata:
  node_type: memory
  type: project
---

On 2026-03-09 the dock printers produced the previous day's manifests for 40 minutes after the clocks changed.
**Why:** the print job's cron entry inherited UTC from the host, so after the time change it fired an hour from the intended local moment.
**How to apply:** every crontab line for depot work sets `CRON_TZ=Europe/Lisbon` explicitly. Check this on new hosts, and prefer a systemd timer with `OnCalendar=` plus a zone for new jobs.

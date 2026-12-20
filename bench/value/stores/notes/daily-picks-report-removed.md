---
name: daily-picks-report-removed
description: "The daily picks report was retired on 2026-03-24; it mailed a one-line empty report every morning, and nobody read it."
metadata:
  node_type: memory
  type: reference
---

The daily picks report (tools/reports/picks_daily.py) was retired on 2026-03-24. It mailed a one-line "0 picks" message to the warehouse leads whenever the day was empty, which on Sundays and holidays taught everyone to ignore it. Replacement: the warehouse dashboard panel "picks per day". The script and its cron entry were deleted; if an old crontab line still exists on Lisbon host 3, remove it.

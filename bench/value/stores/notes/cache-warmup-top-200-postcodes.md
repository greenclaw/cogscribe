---
name: cache-warmup-top-200-postcodes
description: "The 05:30 warm-up script prefetches routes for the 200 busiest postcodes so the first dispatch run is not slow."
metadata:
  node_type: memory
  type: reference
---

A cron job at 05:30 runs scripts/warmup_routes.sh, which asks the route service for the 200 busiest postcodes of the previous week, so the 06:00 dispatch run finds them cached. The list of postcodes comes from a query on last week's scans and is rebuilt every Monday. Without it the first dispatch of the day takes about four minutes longer. It does nothing on Sundays.

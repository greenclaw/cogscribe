---
name: monitoring-uptime-probe-external
description: "An external probe hits https://api.parcelhub.example.com/health every minute from two regions and pages after 3 misses"
metadata:
  node_type: memory
  type: reference
---

An external uptime service probes https://api.parcelhub.example.com/health every 60 seconds from two regions and pages after three consecutive failures. The endpoint runs `SELECT 1` against Postgres through PgBouncer, so a green probe means the database path works, not just nginx. It does not check the cron jobs; those are covered by the freshness dashboard. If you must disable the probe for maintenance, pause it in the provider's UI rather than blocking its IPs, otherwise you forget and it stays red.

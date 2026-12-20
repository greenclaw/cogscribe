---
name: schedule-lib-dropped
description: "The schedule library was tried for in-process timers in the queue worker and removed; cron entries live in deploy/crontab.example."
metadata:
  node_type: memory
  type: project
---

A short experiment embedded the schedule library in the queue worker to run nightly cleanup. **Why:** a worker restart at 02:00 silently skipped the job, and nobody noticed for six nights in March 2026; cron plus a visible log line is easier to audit. **How to apply:** periodic work is a plain command in deploy/crontab.example (copy it into the host crontab by hand). Each such command writes one 'done <name> <seconds>' line to its log so a missing line is easy to spot.

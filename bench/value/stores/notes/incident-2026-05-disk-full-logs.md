---
name: incident-2026-05-disk-full-logs
description: "On 2026-05-21 the Porto host filled its disk with debug logs; logrotate now keeps 14 days and alerts at 85%."
metadata:
  node_type: memory
  type: project
---

On 2026-05-21 the Porto depot host ran out of disk and the queue worker stopped for 50 minutes.
**Why:** a debug flag left on after an investigation wrote 9 GB of logs in two days and no rotation covered that directory.
**How to apply:** logrotate now keeps 14 days of every file in /var/log/ph and a disk alert fires at 85%. When turning debug on for an investigation, put the turn-off in the same message as the turn-on.

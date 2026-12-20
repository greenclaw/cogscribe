---
name: incident-2026-12-02-swapfile-full
description: "On 2026-12-02 ph-app01 swapped heavily during peak because a report run overlapped the consolidation; load hit 14"
metadata:
  node_type: memory
  type: project
---

On 2026-12-02 ph-app01 used its whole 2 GB swap and the load average hit 14; handheld latency went to 6 seconds for about 25 minutes.
**Why:** peak volume stretched consolidation to 58 minutes and it still ran when the 06:30 reports started.
**How to apply:** for the peak the morning reports start at 07:15 UTC, and a guard in the report wrapper waits while the consolidation lock file exists. Watch `vmstat 5` for non-zero si/so before blaming the API.

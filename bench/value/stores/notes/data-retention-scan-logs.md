---
name: data-retention-scan-logs
description: "Raw handheld scan files are kept 400 days and then deleted; aggregated tables are kept indefinitely."
metadata:
  node_type: memory
  type: reference
---

Raw scan files under `/srv/scans/raw/` are deleted after 400 days by `scripts/prune_scans.sh`, a figure chosen to cover one full year plus the carrier claims window of 35 days with a margin. The `scan_daily` aggregate tables stay for good. A legal request in 2026-11 asked for a scan from 2025-08 and we could still answer from raw files; with the old 180 days policy that would have been lost.

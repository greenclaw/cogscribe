---
name: scan-ingest-backfill-procedure
description: "Missing scan days are backfilled from the dock server's spool with scripts/backfill_scans.sh, one day at a time, never in a range."
metadata:
  node_type: memory
  type: project
---

`scripts/backfill_scans.sh <date>` re-reads the dock server spool for a day and re-ingests scans.

**Why:** a range backfill in 2026-10 re-ingested a week while the live job ran and created 5,000 fan-out duplicates that took a day to clean.

**How to apply:** do one date per run, stop the live ingest timer first with `systemctl --user stop scan-ingest.timer`, and restart it afterwards. Check `scan_daily` for the day before and after.

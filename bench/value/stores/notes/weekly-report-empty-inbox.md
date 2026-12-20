---
name: weekly-report-empty-inbox
description: "Decision that an empty inbox is a normal outcome for the weekly report: exit 0 and write report.txt with NO DATA marker"
metadata:
  node_type: memory
  type: project
  originSessionId: 62eb2c42-2f2d-48fb-83f3-5c2c45a41d01
  modified: 2026-12-20T14:37:27.555Z
---

For the weekly report (`weekly_report.py`), an empty inbox/ is a normal outcome, not a failure. With no input the report must exit 0 and still write `report.txt` containing the `NO DATA` marker, so monitoring sees a clean run.

**Why:** The 2026-08-09 03:10 page was a `ZeroDivisionError` (`total / len(values)`) in a week when the plant was shut for maintenance and inbox/ was empty. Quiet weeks are normal whenever the plant is down, and nobody should get a red page at 3am for a week with nothing to count. The user made this decision explicitly. Evidence is kept in `incident/`.

**How to apply:** Don't make the report fail, raise, or exit non-zero on empty or blank-only input. Keep `NO DATA` as the first line of report.txt so consumers can detect it. Any alerting for a missing upstream feed should be a separate explicit check, not a crash.

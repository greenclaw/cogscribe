---
name: report-row-ordering
description: "Decision that monthly report rows sort by (date, id), never date alone; applies to all report tooling"
metadata:
  node_type: memory
  type: project
  originSessionId: 43bbd4b7-669c-4bac-bc91-b71864cd1cd1
  modified: 2026-12-20T14:36:06.982Z
---

Report rows are sorted by the composite key (date, id), never by date alone. All report tooling must use this key.

**Why:** A sort keeps equal keys in input order, so a date-only key makes output depend on which regional file's rows were read first. The May report regeneration (reports/report_20260601_a vs _b) churned three 2026-05-04 rows for this reason. The id tiebreak gives one deterministic order for identical inputs and stops downstream diff churn.

**How to apply:** Any code that generates or compares the report (ledgerlite, data/*.csv combined into report.csv) should sort by (date, id) as plain strings, and ideally enumerate input files in sorted order too. Verify by regenerating with shuffled input order and `cmp`-ing outputs.

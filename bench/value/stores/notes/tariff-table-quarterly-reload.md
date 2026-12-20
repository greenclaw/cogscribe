---
name: tariff-table-quarterly-reload
description: "Carrier tariff CSVs are reloaded on the first Monday of each quarter; a missed reload undercharged EUR 1,840 in April 2026."
metadata:
  node_type: memory
  type: project
---

Carriers publish new rate sheets effective the first Monday of each quarter. Reload with `tools/tariffs/reload.sh <carrier>` which diffs old and new and aborts if any band moves more than 12%.

**Why:** in 2026-04 the Brisa sheet was loaded a week late and we undercharged customers by EUR 1,840.

**How to apply:** put the reload on the Friday checklist before a quarter start and read the diff output, do not just accept it.

---
name: partner-onboarding-checklist
description: "New partner feeds need a sample file, a drop folder, a mapper test and a two-week parallel run before going live."
metadata:
  node_type: memory
  type: project
---

Onboarding a partner feed follows four steps.

**Why:** the 2026-04 Tallow Lane feed went live after a one-day test and broke on encoding in week one.

**How to apply:** get a real sample (not their spec), create the drop with `scripts/new_partner_drop.sh`, write `tests/feeds/test_<partner>.py` from the sample, then run in parallel with the old process for 14 days comparing parcel counts daily. Switch only when the counts match for 5 consecutive days.

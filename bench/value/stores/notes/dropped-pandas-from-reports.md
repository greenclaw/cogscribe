---
name: dropped-pandas-from-reports
description: "pandas was removed from the report scripts in April 2026: 1.4 s import and 380 MB resident on the 512 MB report host."
metadata:
  node_type: memory
  type: project
---

In April 2026 the report scripts were rewritten on csv.DictReader and collections.Counter. **Why:** importing pandas cost 1.4 s per run and the monthly script reached 380 MB resident on the 512 MB report VM, which killed it with the out-of-memory killer twice. The data is under 60k rows, so plain Python takes 0.3 s. **How to apply:** do not reintroduce pandas to tools/reports; if a pivot looks painful, write a small helper in tools/reports/pivot.py. Notebooks outside the repo can still use pandas.

---
name: peak-season-freeze-2026
description: "Production freeze runs 2026-11-23 to 2026-12-24; only fixes labelled hotfix and approved by Priya may ship."
metadata:
  node_type: memory
  type: project
---

No production releases between 2026-11-23 and 2026-12-24 except hotfixes approved by Priya.
**Why:** parcel volume runs about 2.4 times normal in those weeks and the depots cannot absorb a bad release; the 2025 peak lost half a day to a late change.
**How to apply:** merge feature work to main as usual but do not deploy. Label urgent fixes `hotfix`, write the rollback step in the PR, and tell #ph-incidents before shipping. Releases resume 2026-12-28.

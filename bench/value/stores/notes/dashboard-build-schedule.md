---
name: dashboard-build-schedule
description: "Dashboards are prebuilt by reports/dash_build.py at five past each hour; make dash forces a rebuild in about 40 seconds."
metadata:
  node_type: memory
  type: reference
---

Dashboards do not query live. `reports/dash_build.py` runs at five past every hour and writes `dash/cache/*.json`. A fresh number needing a minute-level view should use `make dash`, which takes about 40 seconds on the shared box. Running it while the hourly job runs makes both fail on the sqlite lock; check `pgrep -f dash_build` first. The ops wall screen in the packing hall reloads every 5 minutes and does not show build errors.

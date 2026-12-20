---
name: q4-plan-label-service-retirement
description: "The legacy label service is switched off on 2026-11-06 after the last depot moves; scripts calling it must be gone by 10-30."
metadata:
  node_type: memory
  type: project
---

The legacy label service is scheduled for shutdown on 2026-11-06.
**Why:** its host is out of vendor support and the new service already prints for four of five depots.
**How to apply:** callers must be migrated by 2026-10-30; grep for `labels.example.com/v1`. Tobias handles the last depot (Faro) on 10-23. Do not add features to the old service, and do not keep a fallback to it after the shutdown date.

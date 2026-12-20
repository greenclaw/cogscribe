---
name: dashboard-time-zone-convention
description: "All dashboard timestamps display Europe/Lisbon and are stored as UTC; panels labelled UTC were confusing the evening shift."
metadata:
  node_type: memory
  type: feedback
---

Dashboards store UTC and render Europe/Lisbon.

**Why:** a panel in raw UTC in 2026-07 made the evening shift think a Kestrel pickup was an hour late during summer time.

**How to apply:** in `dash/panels/`, convert with the shared `to_local()` helper at the final step only; if a panel must show UTC, write 'UTC' in its title. Do not convert inside SQL, since aggregation by day then splits differently.

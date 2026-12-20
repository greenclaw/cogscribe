---
name: staging-reset-sunday
description: "The staging database is rebuilt from the anonymised snapshot every Sunday at 03:00; anything kept there is lost."
metadata:
  node_type: memory
  type: reference
---

The staging database is rebuilt every Sunday at 03:00 from the latest anonymised production snapshot, which is taken on Saturday evening. Test data created on staging disappears; keep reusable fixtures in tests/fixtures/ instead. If a Monday demo needs special data, ask Jun to pause the rebuild by touching the file `/srv/ph/staging/.keep-data` before Saturday night.

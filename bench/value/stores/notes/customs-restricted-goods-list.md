---
name: customs-restricted-goods-list
description: "customs/restricted.yaml lists 31 product types that need extra paperwork; lithium batteries and aerosols are the usual blockers."
metadata:
  node_type: memory
  type: reference
---

`customs/restricted.yaml` holds the list of product types that need extra paperwork or cannot ship by air: 31 entries in 2026-12. In practice lithium batteries and aerosols cause most holds. Each entry carries the carrier restrictions as flags, so `carriers/select.py` can skip Kestrel for batteries but allow Norvik surface. Adding a type needs a note from compliance in the commit message; Dana signs off on the list every quarter, next on 2027-01-12.

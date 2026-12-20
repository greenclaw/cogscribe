---
name: carrier-service-code-map
description: "carriers/service_map.yaml maps ECO, EXP and NEXT to each carrier's own service codes; an unknown code raises instead of defaulting."
metadata:
  node_type: memory
  type: reference
---

`carriers/service_map.yaml` translates our three service levels (ECO, EXP, NEXT) to carrier codes: Brisa uses STD-2, PRI-1 and PRI-0; Kestrel uses E2, E1 and N0; Norvik has only two levels, so NEXT maps to its express code with a warning. An unknown or empty service raises `UnknownService`. In 2026-08 a default to economy sent 60 next-day parcels slow, so do not add a default.

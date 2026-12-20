---
name: duplicate-parcel-detection-rule
description: "Two parcels with the same recipient, weight and postcode inside 90 minutes are flagged as possible duplicates and held for review."
metadata:
  node_type: memory
  type: project
---

The duplicate guard in `dq/dups.py` holds a parcel when another exists with the same recipient name, postcode and weight (within 10 g) created less than 90 minutes earlier.

**Why:** a retried partner upload in 2026-08 shipped 63 duplicate parcels worth about 2,100 EUR of goods.

**How to apply:** held parcels show in `ops/held.csv`; release with `dq release <id>` only after a human has checked. Do not widen the 90-minute window without asking ops.

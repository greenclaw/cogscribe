---
name: dedup-key-order-id-forbidden
description: Never dedupe on order_id alone in consolidation; replacement key deliberately undecided (data-ownership question)
metadata:
  node_type: memory
  type: project
  originSessionId: 29614db1-68f6-4da3-81ed-f4f8c3a83476
  modified: 2026-12-20T14:07:01.124Z
---

July 2026 incident: consolidation_step.py deduplicated on order_id alone. Two suppliers reuse the same id range, so 1,214 valid delta orders were silently dropped as "duplicates". Written up in incidents/july_reconciliation_postmortem.md.

Decision: do not deduplicate on order_id alone, ever.

**Why:** order_id is not unique across suppliers. The replacement key is deliberately NOT chosen: it is a data-ownership question for people outside this work.

**How to apply:** Don't introduce or restore order_id-only dedup. Don't pick or assume a replacement key (including `(supplier, order_id)`) on your own; flag it as an open decision for the data owners. July recovery of the 1,214 orders is pending that decision.

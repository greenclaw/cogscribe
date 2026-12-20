---
name: pt118-ascending-recorded-at
description: Everything sent to partner pt-118 must be ordered oldest recorded_at first (ascending) inside every request
metadata:
  node_type: memory
  type: feedback
  originSessionId: c899590a-a3ab-4f59-a4d9-e5f01a63194b
  modified: 2026-12-20T14:33:36.381Z
---

Anything we send to partner pt-118 goes oldest `recorded_at` first: rows are in ascending `recorded_at` order inside every request.

**Why:** pt-118's loader overwrites on out-of-order arrival instead of rejecting, and keeps the last row it processes per sensor without comparing stamps. Ticket PT118-4471: the 2026-07-08 replay used collector write order, so stale values (e.g. sensor 4471-B: 612 stamped 2026-07-02 over 655 stamped 2026-07-06) ended up in their ledger.

**How to apply:** Sort by `recorded_at` ascending (stable tie-break, e.g. row id) before building any pt-118 payload, replays and retries included. Sort the whole set before splitting into batches so order also holds across consecutive requests. Keep within the 25-record push limit, see [[atlas-batch-limit]]. Don't treat an accepted/`failed=0` result as proof of correct order, since pt-118 accepts out-of-order rows.

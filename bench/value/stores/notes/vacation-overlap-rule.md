---
name: vacation-overlap-rule
description: "At most two engineers may be off at once; vacations are entered on the shared calendar at least three weeks ahead."
metadata:
  node_type: memory
  type: project
---

At most two of the six engineers are on leave at the same time, and nobody goes on leave in the last two weeks before a release freeze.
**Why:** summer 2026 left one person covering on-call and the order feed for ten days.
**How to apply:** enter leave on the shared calendar at least three weeks ahead; overlapping requests are settled by who booked first. Before leave, write a handover note on your open cards.

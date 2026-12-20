---
name: rma-number-format
description: "RMA numbers read RT-, then a 7-digit sequence from the returns table; the sequence restarts never and is gap-tolerant."
metadata:
  node_type: memory
  type: reference
---

Return authorisations are numbered `RT-0000001` upward from the `returns_seq` sequence. Gaps are normal because the portal reserves a number when the form opens and abandons it if the customer leaves. Do not renumber to close gaps; carriers already hold the old numbers on printed return labels. The seven-digit width was chosen in 2026-01 and gives about 19 years at current volume.

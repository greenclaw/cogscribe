---
name: rma-numbers-single-counter
description: "Return authorisation numbers come from one counter in returns.db, unique across all suppliers and depots, reset never."
metadata:
  node_type: memory
  type: reference
---

Return authorisation (RMA) numbers are issued from a single counter in the returns database, so a number is unique across all suppliers and depots and never resets. Shape: RMA-<year>-<five digits>, and the five digits are not reused within a year. This is why the returns desk can quote an RMA number alone on the phone. The counter lives in the table `rma_seq`; Jun runs the weekly check for gaps.

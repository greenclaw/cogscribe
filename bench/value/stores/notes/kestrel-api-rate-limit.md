---
name: kestrel-api-rate-limit
description: "Kestrel's label API allows 5 requests per second per account; bursts above that return 429 with a 2 second Retry-After."
metadata:
  node_type: memory
  type: reference
---

Kestrel Express limits label requests to 5 per second per account and answers 429 with `Retry-After: 2`. The label batch for the 06:00 wave exceeds that, so `labels/kestrel.py` spaces calls 220 ms apart through a plain sleep instead of a token bucket. If a second tool uses the same account at the same moment (the returns portal does at times), both slow down; ask in the ops chat before running mass relabelling between 05:30 and 07:00.

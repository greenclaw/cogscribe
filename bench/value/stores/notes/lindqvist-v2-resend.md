---
name: lindqvist-v2-resend
description: "Lindqvist Outdoor reissues an order file with suffix _v2 when stock changes; only the highest version is processed."
metadata:
  node_type: memory
  type: reference
---

When stock changes, Lindqvist Outdoor sends the same order file again, renamed `orders_YYYYMMDD_v2.csv`, then `_v3`. Each version is complete, not a delta. `feeds/lindqvist/pick.py` picks only the highest version per date and ignores the rest; before that was written, 410 orders were duplicated on 2026-05-19. If both a `_v2` and a file with no suffix show up on the same day, the suffixed one wins even if it is older by mtime.

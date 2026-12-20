---
name: log-shipping-none-local-only
description: "Logs stay on each host; there is no ELK/Loki; for cross-host questions use `ssh -J` with grep and keep timestamps in UTC"
metadata:
  node_type: memory
  type: reference
---

There is no central log system. Each host keeps its own logs; for cross-host questions, ssh to each and grep, using the same UTC timestamps. A Loki setup was proposed in 2026-10 and deferred: total logs are under 2 GB a day and the team of four rarely needs more than a grep across three hosts. `zgrep` works on the rotated files back to 30 days. Handheld request logs on ph-app01 are the most useful source, since each request carries a unit id; grep for PH-017 style ids to follow one device.

---
name: dead-letter-retention-14-days
description: "Failed jobs in the dead-letter table are kept 14 days and purged by the nightly job at 02:40; extend with a pin flag."
metadata:
  node_type: memory
  type: reference
---

Jobs that exhaust their attempts go to the dead_letter table and are kept for 14 days. The purge runs nightly at 02:40 Lisbon time. A row with `pinned = true` is kept until someone unpins it; use that during an investigation, since the payload is the only record of what a partner sent. Counting dead letters is on the throughput dashboard under "failed jobs".

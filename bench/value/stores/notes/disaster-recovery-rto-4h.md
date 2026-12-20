---
name: disaster-recovery-rto-4h
description: "Agreed recovery target if ph-db01 dies: back in service within 4 hours on a rented replacement with data up to the last dump"
metadata:
  node_type: memory
  type: reference
---

The agreed target if ph-db01 is lost: service back within 4 hours, with up to 24 hours of data loss (the nightly dump). The plan is to rent a replacement server, restore the dump from ph-bk01 and repoint PgBouncer; steps are in docs/ops/dr.md. Management accepted the 24 h loss in 2026-05 over the cost of streaming replication. Honest status: the restore part is drilled quarterly, but the full cutover, including DNS and handheld reconnection, has never been rehearsed.

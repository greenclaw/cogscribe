---
name: db-index-orders-created-at
description: "Index orders_created_at_idx added 2026-08-26 CONCURRENTLY; cut the morning dashboard query from 14 s to 0.3 s"
metadata:
  node_type: memory
  type: reference
---

The morning dashboard query filtered orders by created_at and did a sequential scan over 3.1 million rows, 14 seconds on a good day. On 2026-08-26 orders_created_at_idx was added with CREATE INDEX CONCURRENTLY; the build took 9 minutes and blocked nothing. The query now takes 0.3 s. Index size is 68 MB. The statement lives in ops/sql/2026-08-26-orders-created-at.sql so a rebuilt database gets it. Note that CONCURRENTLY cannot run inside a transaction, so psql must not be given -1.

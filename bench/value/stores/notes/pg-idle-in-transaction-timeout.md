---
name: pg-idle-in-transaction-timeout
description: "idle_in_transaction_session_timeout = 10min on ph-db01 since 2026-04-17, set after a stuck GUI session blocked vacuum"
metadata:
  node_type: memory
  type: project
---

Since 2026-04-17 ph-db01 has idle_in_transaction_session_timeout = 10min.
**Why:** a forgotten transaction held by a desktop client kept the xmin horizon back for 19 hours and autovacuum could not clean orders.
**How to apply:** in a manual psql session, do not BEGIN and then go to lunch; the server will terminate the backend and you will see 'terminating connection due to idle-in-transaction timeout'. For long investigations use read-only queries outside a transaction, or `SET LOCAL idle_in_transaction_session_timeout = 0` in that transaction deliberately.

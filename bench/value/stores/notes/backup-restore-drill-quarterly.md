---
name: backup-restore-drill-quarterly
description: "A restore drill of the orders dump onto a scratch database is done every quarter; the last one took 41 minutes"
metadata:
  node_type: memory
  type: reference
---

A backup nobody restores is a hope. Every quarter one engineer restores the latest dump from ph-bk01 into the scratch database ph_restore_test on ph-db01 and runs row counts against production. The 2026-09-18 drill took 41 minutes end to end (copy 6, restore 31, check 4). Previous drill in June found the dump role missing a grant, since fixed. Next drills: 2026-12-18 and 2027-03-19. Drop ph_restore_test afterwards; it holds real customer addresses.

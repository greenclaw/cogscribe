---
name: claims-digest-empty-exit-3
description: "The carrier claims digest exits with status 3 when the claims mailbox has no new messages, so cron mails the owner."
metadata:
  node_type: memory
  type: reference
---

The carrier claims digest (tools/claims/digest.py, Mondays 07:00) exits with status 3 when the claims mailbox has no new messages, and writes no file. Cron's mail-on-failure is wanted there: a silent week usually means the mail forwarding broke. Nadia receives the cron mail and checks the forwarding rule. Exit 0 means a digest was written; exit 1 means a parse error in some message.

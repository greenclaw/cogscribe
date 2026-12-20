---
name: feedback-leave-breadcrumbs-after-manual-fix
description: "After any manual change on a host, add a line to /var/log/parcelhub/manual-changes.log with date, initials and what"
metadata:
  node_type: memory
  type: feedback
---

After any manual change on a production host, append one line to /var/log/parcelhub/manual-changes.log: UTC date, initials, what and why.
**Why:** on 2026-09-30 a mystery sysctl difference between ph-app01 and the rebuilt test VM cost half a day, and the person who made it had forgotten.
**How to apply:** `echo "$(date -u +%F) rk: raised somaxconn to 1024 for nginx backlog" >> /var/log/parcelhub/manual-changes.log`. Then, if it should last, put it in the repo's ops files in the same week.

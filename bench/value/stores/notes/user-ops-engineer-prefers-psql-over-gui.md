---
name: user-ops-engineer-prefers-psql-over-gui
description: "The infra owner works in psql and tmux on the host and distrusts GUI DB clients after one holding a transaction open"
metadata:
  node_type: memory
  type: user
---

The engineer who owns infrastructure works in psql inside tmux on the jump host and prefers explanations as shell commands they can paste, not screenshots. They avoid GUI database clients since 2026-04, when one left an 'idle in transaction' session open overnight and blocked autovacuum on orders. When suggesting database checks, give psql one-liners with \x or -c, mention the host explicitly, and say whether a command is read-only. They read long logs with less -S and appreciate a grep pattern more than a pasted excerpt.

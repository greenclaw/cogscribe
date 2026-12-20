---
name: tmux-session-naming-ops-hosts
description: "Long-running manual work on hosts goes into a tmux session named <initials>-<task>; others may look but not type"
metadata:
  node_type: memory
  type: user
---

The infra people run long manual jobs (reindex, repack, restore) in tmux sessions named <initials>-<task>, for example rk-repack-events. Others attach read-only with `tmux attach -r -t rk-repack-events`. Before starting such a job, post the session name in #ops. If you find an unnamed session on a host, ask before killing it; in 2026-03 someone ended a running pg_repack that way and had to restart a two-hour job. Sessions that finished should be closed, not left open for weeks.

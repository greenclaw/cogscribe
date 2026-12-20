---
name: feedback-name-the-host-in-commands
description: "In notes and chat, always say which host a command runs on; the same hostname-less command did damage twice"
metadata:
  node_type: memory
  type: feedback
---

When writing or pasting a shell command, say which host it belongs to.
**Why:** twice (2026-02-18 and 2026-08-03) a `systemctl restart` copied from a runbook was run on ph-db01 instead of ph-app01; the second time it interrupted the dump.
**How to apply:** prefix runbook steps with the host in brackets, e.g. `[ph-app01] systemctl reload nginx`. In the ssh config, hosts have different prompt colours (db red, app green, backup blue); do not change those.

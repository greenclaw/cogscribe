---
name: feedback-secrets-never-in-crontab
description: "Credentials for jobs come from /etc/parcelhub/env (mode 0640, group deploy), never inline in a crontab or command line"
metadata:
  node_type: memory
  type: feedback
---

Keep credentials out of crontab lines and command arguments; read them from /etc/parcelhub/env (mode 0640, group deploy).
**Why:** in 2026-05 a mail password pasted inline into a cron entry showed up in `ps` output and in the cron log, and had to be rotated.
**How to apply:** source the env file in the wrapper script or use `EnvironmentFile=` in a unit. Never echo the variables in a job. If a secret does leak into a log, rotate it the same day and note it in docs/ops/rotation.md.

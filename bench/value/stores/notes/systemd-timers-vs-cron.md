---
name: systemd-timers-vs-cron
description: "Do not migrate the ph-app01 crontab to systemd timers; decided 2026-07-02 because the team reads crontab faster"
metadata:
  node_type: memory
  type: feedback
---

Keep scheduled jobs in the crontab on ph-app01; do not convert them to systemd timers.
**Why:** discussed 2026-07-02. Timers give nicer logging and dependency handling, but the whole schedule currently fits on one screen and every engineer can read it; a unit-per-job layout would scatter it over 14 files.
**How to apply:** add new jobs as crontab lines with flock. If someone proposes timers again, point to this note; revisit only if the job count passes about 30.

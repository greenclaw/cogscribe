---
name: feedback-dont-edit-prod-crontab-directly
description: "Edit ops/crontab.ph-app01 in the repo and install with the make target; never crontab -e on the host"
metadata:
  node_type: memory
  type: feedback
---

Change the crontab through ops/crontab.ph-app01 in the repo, then run `make install-cron` from ops/.
**Why:** on 2026-08-11 a live `crontab -e` fix was wiped by the next install, and the stock sync disappeared for two days.
**How to apply:** the make target diffs the installed crontab against the file and refuses if they differ, printing the diff; if the host has a change nobody committed, copy it into the repo first. The only exception is commenting entries out during a restart, which must be undone the same hour.

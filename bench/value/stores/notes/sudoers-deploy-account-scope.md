---
name: sudoers-deploy-account-scope
description: "The shared deploy account can sudo only systemctl reload/restart for parcelhub units, nginx -t and journalctl; everything else asks a human"
metadata:
  node_type: memory
  type: reference
---

The shared 'deploy' account on ph-app01 may use sudo for exactly these: systemctl start/stop/restart/reload on parcelhub-* units, nginx -t and nginx -s reload, and journalctl. Nothing else, no shell. The rules are in /etc/sudoers.d/deploy, edited only with visudo -f, and mirrored in ops/sudoers/deploy in the repo. Package upgrades, edits of /etc and anything on the database host need a personal account with sudo, which the three infra people have. If a runbook step says sudo and fails for deploy, that step is meant for a personal account.

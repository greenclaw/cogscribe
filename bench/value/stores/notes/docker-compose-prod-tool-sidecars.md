---
name: docker-compose-prod-tool-sidecars
description: "Only two things run in containers on ph-app01: the metrics exporter and the mail relay; everything else is plain systemd/cron"
metadata:
  node_type: memory
  type: reference
---

Despite the CI using Docker, ph-app01 itself runs just two containers, defined in /opt/parcelhub/compose/docker-compose.yml: prom/node-exporter on port 9100 and a small SMTP relay on 2525 that forwards to the mail provider. The Python tools run from a virtualenv at /opt/parcelhub/venv, called by cron or systemd. Plans to containerise the tools were dropped in 2026-06: the engineers wanted fewer moving parts, and the venv is rebuilt in about two minutes from the lock file.

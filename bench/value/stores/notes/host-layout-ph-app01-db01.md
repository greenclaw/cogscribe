---
name: host-layout-ph-app01-db01
description: "ph-app01, ph-db01, ph-bk01 and ph-ci01: which box runs what, with their 192.0.2.x addresses"
metadata:
  node_type: memory
  type: reference
---

Four long-lived hosts, all in 192.0.2.0/24. ph-app01 (192.0.2.11) runs the cron jobs and the order-feed tools. ph-db01 (192.0.2.12) holds the only Postgres instance, no replica. ph-bk01 (192.0.2.13) is the backup target, spinning disks, 4 TB. ph-ci01 (192.0.2.20) hosts the CI runners. Handheld API traffic hits ph-app01 through the nginx on port 8443. Nothing else is permanent; anything else you find in the ssh config was a one-off.

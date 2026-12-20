---
name: incident-2026-05-08-ntp-drift
description: "ph-db01 clock drifted 4 minutes in May 2026 because chrony was stopped by a package upgrade"
metadata:
  node_type: memory
  type: project
---

On 2026-05-08 invoices showed timestamps four minutes behind the app host. ph-db01's clock had drifted because an unattended upgrade replaced chrony with systemd-timesyncd, which was masked.
**Why:** nobody monitored clock offset.
**How to apply:** an alert now fires when chrony offset exceeds 2 s on any host (rule in monitoring/rules/time.yml). After any OS upgrade run `chronyc tracking` on that host and confirm 'Leap status: Normal'.

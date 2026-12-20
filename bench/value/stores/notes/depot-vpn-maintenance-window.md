---
name: depot-vpn-maintenance-window
description: "The depot VPN is under maintenance on Wednesdays 22:00-23:00 Lisbon time; do not schedule deploys or long jobs then."
metadata:
  node_type: memory
  type: reference
---

The network provider patches the depot VPN every Wednesday between 22:00 and 23:00 Lisbon time; tunnels drop for a few minutes at a time. Do not schedule deploys, backups or long-running jobs in that hour, and expect the `depot-lan` runner to lose its connection if a job is running. Alerts for "host unreachable" at that time can be ignored if they clear within ten minutes.

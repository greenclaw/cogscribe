---
name: alert-routing-chat-vs-pager
description: "Alerts go to #alerts-warn (chat) or the pager by severity label; severity=page is set only in monitoring/rules files"
metadata:
  node_type: memory
  type: reference
---

Alertmanager routes by the severity label. severity=page goes to the pager phone and #ops; severity=warn goes only to #alerts-warn. Silences made in the UI should be 8 hours at most and carry a name and a reason; a silence with no reason is deleted by the next on-call. Grouping is by alertname and host with a 2-minute wait, so a disk event on two hosts arrives as two pages, not one. Routing config is monitoring/alertmanager.yml; test changes with `amtool check-config` before reload.

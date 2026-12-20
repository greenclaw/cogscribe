---
name: grafana-dashboards-where
description: "Grafana lives at grafana.example.com; three dashboards matter: Hosts, Cron freshness and Handheld API"
metadata:
  node_type: memory
  type: reference
---

Grafana is at grafana.example.com behind the office VPN. Three dashboards matter. 'Hosts' shows CPU, memory, disk for the four machines. 'Cron freshness' plots seconds since each job last wrote its success marker file; anything above 2x its period turns red. 'Handheld API' has p50/p95 latency and the 5xx rate from nginx logs. Dashboard JSON is exported to monitoring/dashboards/ in the repo; edit in the UI, then re-export, do not hand-edit the JSON.

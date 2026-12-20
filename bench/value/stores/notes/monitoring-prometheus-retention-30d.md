---
name: monitoring-prometheus-retention-30d
description: "Prometheus keeps 30 days at 15 s scrape; a 5 GB volume on the monitoring host; long-term trends need the monthly CSV export"
metadata:
  node_type: memory
  type: reference
---

Prometheus runs on the small monitoring VM (192.0.2.30) with a 15-second scrape interval and 30 days of retention, about 5 GB on disk. For longer trends, a monthly job exports six key series (disk per host, p95 API latency, dump duration, scan events per day, 5xx count, CI duration) to CSV under docs/ops/trends/. When someone asks 'was it slower last spring', that CSV is the only source. The VM itself is not backed up; its config is in the repo and rebuilds in half an hour.

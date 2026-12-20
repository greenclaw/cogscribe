---
name: cron-success-marker-pattern
description: "Each cron wrapper touches /var/lib/parcelhub/ok/<job> on success; the freshness dashboard reads the file mtimes"
metadata:
  node_type: memory
  type: reference
---

Every cron job runs through /opt/parcelhub/bin/run-job, a short shell wrapper. On exit code 0 it touches /var/lib/parcelhub/ok/<job>; on failure it leaves the old marker and writes the last 20 log lines to the job's .err file next to it. node-exporter's textfile collector turns marker mtimes into a metric, which the 'Cron freshness' dashboard plots. A job that exits 0 without doing work still looks healthy here, so the marker proves only that it ran, not that its output is right.

---
name: dashboard-sla-panel-colors
description: "On the delivery SLA panel green means 97% or more on time, amber 94 to 97, red below 94; set after the 2026-06 review."
metadata:
  node_type: memory
  type: reference
---

The delivery SLA panel in the ops dashboard changed its colours in 2026-06: green at 97% on-time or better, amber from 94 to under 97, red below 94. Before that red began at 90, which hid a slow decline. The thresholds are in `dash/config/sla.yaml`, one set per carrier, with Kestrel at 95/92 because of its Sunday gap. On-time means delivered by the promised date end of day, using the carrier's `delivered_at` and the customer's local zone.

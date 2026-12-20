---
name: grafana-depot-throughput-board
description: "The Depot throughput dashboard at grafana.example.com/d/ph-depot shows parcels per hour per depot; the 2,000/h line is the alert level."
metadata:
  node_type: memory
  type: reference
---

The Depot throughput dashboard is at https://grafana.example.com/d/ph-depot. It plots parcels scanned per hour for each depot with a red line at 2,000 per hour, which is where the dock lines saturate. The panel "scan lag" is the first thing to look at when a depot says the system is slow; lag over 90 seconds usually means the queue worker is behind, not the depot network.

---
name: monitoring-synthetic-order-check
description: "Every 10 minutes a script creates and cancels a test order for customer TEST-000 to prove the write path works end to end"
metadata:
  node_type: memory
  type: reference
---

A small job on ph-app01 runs every 10 minutes: it creates an order for the dummy customer TEST-000 through the real API, reads it back, cancels it, and records the latency. Three consecutive failures page. Reports and invoices exclude that customer by a filter in the base view v_orders_billable; if you add a new report view, include the filter or the totals gain 144 phantom orders a day. The job's credentials are a dedicated API token with scope 'test', rotated with the others every 90 days.

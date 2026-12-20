---
name: bank-file-format-switch-june
description: "The bank stops the old statement format after 2026-06-30; billing-kit's reconciliation must read the new camt format by then."
metadata:
  node_type: memory
  type: project
---

The bank retires the old fixed-width statement format after 2026-06-30.
**Why:** reconciliation in billing-kit reads that format; without the new camt files the finance team would match payments by hand at month end.
**How to apply:** Marta owns the change; the parser goes in tools/billing-kit/recon/ with fixtures of the bank's sample files. Keep both readers until the first month closes on the new format (2026-07-31), then remove the old one.

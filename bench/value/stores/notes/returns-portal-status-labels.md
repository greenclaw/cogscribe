---
name: returns-portal-status-labels
description: "The customer-facing return statuses are Requested, Label sent, Received, Inspected and Refunded; internal states map onto them."
metadata:
  node_type: memory
  type: reference
---

The customer sees five return statuses. Internally there are nine states in `returns/states.py`; the mapping table at the bottom of that file folds 'photo_pending' and 'approved' into Requested, 'in_transit' into Label sent, and 'grading' into Received. Support wanted a sixth label for 'Photos needed' in 2026-10, but it was rejected because it duplicated the emailed prompt. Copy changes need the content team's approval because the same words appear in emails.

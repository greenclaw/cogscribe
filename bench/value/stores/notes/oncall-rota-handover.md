---
name: oncall-rota-handover
description: "On-call rotates weekly, swaps on Monday 09:00; the outgoing engineer posts a handover note in #ph-oncall."
metadata:
  node_type: memory
  type: reference
---

On-call rotates weekly among five engineers and changes hands on Monday at 09:00. The outgoing person posts a handover note in #ph-oncall: open incidents, flaky jobs, anything deferred. Swaps are agreed in the same channel and then recorded in the pager rota; an unrecorded swap does not move the page. On-call has no code-freeze exemption, so it still follows the peak-season rules.

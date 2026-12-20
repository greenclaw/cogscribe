---
name: feedback-tell-depots-in-plain-words
description: "Incident updates go to depot managers in plain words: what they cannot do, since when, what to do meanwhile"
metadata:
  node_type: memory
  type: feedback
---

Incident updates to depot managers say what they cannot do, since when, what to do meanwhile, and when the next update comes.
**Why:** during the 2026-11-04 sync storm our update said 'API 503 due to pool saturation'; managers could not tell whether to keep scanning or wait.
**How to apply:** use four lines: Impact / Since / Workaround (e.g. 'scan to paper manifest, we will key it later') / Next update at HH:MM local. Keep hostnames and error codes for the engineers' thread.

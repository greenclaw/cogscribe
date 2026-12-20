---
name: feedback-no-friday-deploys
description: "No production changes after 14:00 on Fridays unless it fixes a live outage; agreed after the 2026-03-27 rollback"
metadata:
  node_type: memory
  type: feedback
---

No production deploys or config changes after 14:00 on Fridays, unless it fixes an outage in progress.
**Why:** the 2026-03-27 deploy at 16:30 broke label printing at two depots; it was found Saturday 07:00 and the weekend shift had nobody to escalate to.
**How to apply:** if a change cannot wait until Monday, tell the on-call engineer and agree a check time on Saturday morning. Pure documentation or CI-only changes are exempt.

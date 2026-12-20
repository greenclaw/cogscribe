---
name: feedback-pager-ack-in-channel
description: "When paged, post 'ack' with the alert name in #ops within 5 minutes, even if you only start looking"
metadata:
  node_type: memory
  type: feedback
---

When you are paged, post 'ack <alert name>' in #ops within five minutes.
**Why:** twice in 2026-03 two engineers debugged the same disk alert separately, because the first one fixed it silently and the second saw the page late.
**How to apply:** ack first, investigate second; post a one-line result when done ('cleared, was nginx logs'). If you cannot act within 15 minutes, say so and name who takes over rather than letting the page re-fire.

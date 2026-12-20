---
name: owner-queue-worker-jun
description: "Jun Hasegawa owns the queue worker (tools/qworker) and its on-call runbook; ping him before changing job payload shapes."
metadata:
  node_type: memory
  type: reference
---

Jun Hasegawa owns tools/qworker/ and its runbook page. Producers elsewhere in the monorepo enqueue JSON payloads, so any change to a payload's fields needs a heads-up to him first and a version bump in the payload's `v` field. He prefers a short written proposal in the incidents-adjacent thread over a drive-by PR, and he reviews on Mondays and Thursdays.

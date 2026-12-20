---
name: rejected-go-rewrite-orderfeed
description: "Rejected 2026-05-12: rewriting the order feed in Go; the gain was small and only two people could maintain it."
metadata:
  node_type: memory
  type: project
---

Rejected (2026-05-12): rewrite the order feed in Go for speed.
**Why:** a profile showed 80% of a run is waiting on the supplier API, so a faster language saves seconds out of eleven minutes, and only two engineers could review Go.
**How to apply:** do not re-propose a language rewrite for I/O-bound tools. If the feed gets slower, look at request concurrency first, and bring a profile with the proposal.

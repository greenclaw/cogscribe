---
name: rejected-nightly-slack-digest
description: "Rejected 2026-08-25: a nightly bot posting job results to chat; failures already page and successes are noise."
metadata:
  node_type: memory
  type: project
---

Rejected (2026-08-25): a bot that posts a nightly summary of all job results in chat.
**Why:** failures already page the on-call engineer; a daily list of successes trains people to ignore the channel, as happened with the old email digest.
**How to apply:** do not add success notifications. If a job's silence is the danger, add a dead-man check that pages when it does not run, and propose it as its own card.

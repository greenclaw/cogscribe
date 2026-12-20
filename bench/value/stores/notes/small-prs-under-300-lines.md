---
name: small-prs-under-300-lines
description: "Reviewers want pull requests under roughly 300 changed lines; larger work is split by tool before opening."
metadata:
  node_type: memory
  type: feedback
---

Keep each PR under about 300 changed lines and touching one tool directory under tools/.
**Why:** Priya reviews between dock calls and rejected a 1,100-line billing-kit PR in April 2026 unread; the rewrite took longer than splitting would have.
**How to apply:** if a change spans two tools, open a base PR with the shared helper first, then one PR per tool that uses it. Generated files do not count toward the limit.

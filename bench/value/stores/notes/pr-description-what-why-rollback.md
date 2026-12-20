---
name: pr-description-what-why-rollback
description: "Every PR description has three headings: What, Why, Rollback; reviewers skip PRs without the Rollback line."
metadata:
  node_type: memory
  type: feedback
---

Every PR body has three short sections: What, Why, Rollback.
**Why:** reviewers read the Rollback line first to judge risk, and after an unreviewable PR in May 2026 Priya decided PRs lacking it go back unread.
**How to apply:** Rollback can be "revert the commit, no data change" or the exact commands. Put the board card key (PH-nnn) in What. Keep Why to two sentences.

---
name: review-size-limit-400
description: "Pull requests over roughly 400 changed lines get asked to split; mechanical moves go in their own commit marked 'move only'."
metadata:
  node_type: memory
  type: feedback
---

Reviewers ask to split PRs above about 400 changed lines, excluding lock files and vendor/. **Why:** the average time to a first useful review comment was 3 days on large PRs and 4 hours on small ones in the first half of 2026. **How to apply:** if a refactor must be big, make the file moves a separate commit titled 'move only: ...' with no edits inside moved code, so git show -M proves it. Reviewers read that commit in a minute and spend their attention on the real change.

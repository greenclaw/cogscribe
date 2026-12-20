---
name: commit-subject-tool-prefix
description: "Commit subjects start with the tool directory name, a colon, then an imperative verb, no trailing period, max 60 chars."
metadata:
  node_type: memory
  type: feedback
---

Commit subject format: `<tool>: <imperative verb> <thing>`, for example `roster: drop empty depot rows`. Maximum 60 characters, no full stop, no conventional-commit type.
**Why:** owners find their history with `git log --grep '^billing-kit:'`, which only works when every subject carries the prefix.
**How to apply:** repo-wide changes use `repo:` as the prefix. Put ticket keys such as PH-412 in the body, not the subject.

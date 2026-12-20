---
name: commit-prefix-by-tool
description: "Commit subjects start with the tool name and a colon (billing: ..., roster: ...); repo-wide changes use repo:. Squash-merge keeps the PR title."
metadata:
  node_type: memory
  type: reference
---

Commit and PR titles take the form '<tool>: <imperative summary>', for example 'billing: skip zero-quantity lines in statements'. Cross-cutting changes use 'repo:' and CI changes 'ci:'. The merge button is set to squash, using the PR title as the commit subject, so the title is what ends up in git log and in the Friday digest of merged PRs the team skims. A CI job rejects titles with no known prefix. The list of prefixes is in .github/prefixes.txt; add yours there when you create a tool.

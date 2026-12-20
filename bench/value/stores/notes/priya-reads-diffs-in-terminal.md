---
name: priya-reads-diffs-in-terminal
description: "Priya Venkat reviews diffs with git difftool and delta in a terminal, so commit-by-commit structure matters more to her than the PR summary."
metadata:
  node_type: memory
  type: user
---

Priya Venkat reviews almost entirely in a terminal with delta and a side-by-side pager, walking commit by commit instead of reading the combined PR diff. Commits that mix a rename with an edit are hard for her to follow, and she will ask for them to be split. She also reads at 100 columns on a 13-inch laptop, so lines over that width wrap badly in her view. When requesting her review, make sure each commit builds and passes make fast on its own, since she checks out intermediate commits when something looks odd.

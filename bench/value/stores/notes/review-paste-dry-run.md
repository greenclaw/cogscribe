---
name: review-paste-dry-run
description: "Pull requests that change a tool's output must paste a --dry-run diff or sample in the description; reviewers skip PRs without one."
metadata:
  node_type: memory
  type: feedback
---

If your change alters what a tool writes or prints, the PR description shows the result of the tool's --dry-run on the sample input, before and after. **Why:** most tools write files that other people consume, and code review alone missed output changes three times in 2026, once during a statement layout tweak. **How to apply:** run with --dry-run against tests/fixtures or the dev seed data, paste the diff in a fenced block, and say which fixture. If the tool lacks --dry-run, adding it is part of the PR.

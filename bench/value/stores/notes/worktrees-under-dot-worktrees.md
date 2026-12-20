---
name: worktrees-under-dot-worktrees
description: "The user works in git worktrees under .worktrees/ inside the checkout, one per branch, and never switches branches in place."
metadata:
  node_type: memory
  type: user
---

The user never switches branches inside the main checkout; each task gets a worktree at .worktrees/<branch-slug>/, which is gitignored. Run commands from inside that worktree and do not `cd` back to the root. Virtual environments are per worktree (`uv sync` after creating one). Delete a worktree only after the PR is merged, and list what will go first, since stale ones sometimes hold unpushed commits.

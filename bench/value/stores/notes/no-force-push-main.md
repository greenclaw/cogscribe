---
name: no-force-push-main
description: "main is protected against force-push and direct pushes; feature branches may be force-pushed with --force-with-lease only."
metadata:
  node_type: memory
  type: feedback
---

main accepts merges through pull requests only and refuses force-push. On your own branch use git push --force-with-lease, never plain --force. **Why:** in March 2026 a plain force-push to a shared branch erased a colleague's two commits; the reflog saved them but only because the host had not yet garbage-collected. **How to apply:** set git config alias.pushf 'push --force-with-lease'. If two people share a branch, say so in the PR description and rebase only after telling them.

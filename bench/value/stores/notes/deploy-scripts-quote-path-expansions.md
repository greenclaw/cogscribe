---
name: deploy-scripts-quote-path-expansions
description: "Rule for all deploy scripts: always double-quote path variable expansions; unquoted is a review blocker"
metadata:
  node_type: memory
  type: feedback
  originSessionId: 2c33d38a-399c-494a-a6eb-7fb058527f2c
  modified: 2026-12-20T14:35:10.686Z
---

In deploy.sh and every deploy script, every path variable expansion must be double-quoted ("$TARGET", "$TARGET/app", "$1", etc.). An unquoted expansion in a deploy script is a review blocker.

**Why:** Prod hosts have spaces in release directory names (e.g. `/srv/releases/June Launch/rel-142`). Unquoted `$TARGET` word-splits, so release 142 failed on prod-web1 (mkdir/cp got split args, left stray `/srv/releases/June` and `Launch/rel-142/app/` in the checkout). Staging used space-free names so it stayed green.

**How to apply:** When writing or reviewing any deploy script, quote all path expansions, use `--` before path args, and flag any unquoted expansion as blocking. deploy.sh was fixed accordingly (`TARGET=${1:?usage...}`, `mkdir -p -- "$TARGET/app"`, `cp -- app/main.py "$TARGET/app/"`).

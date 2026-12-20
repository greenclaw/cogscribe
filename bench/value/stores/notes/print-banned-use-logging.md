---
name: print-banned-use-logging
description: "Library code logs through logging; print is allowed only in cli.py output paths, enforced by ruff T20 with per-file ignores."
metadata:
  node_type: memory
  type: feedback
---

Under tools/ and billingkit/, only cli.py modules may call print. Everything else uses logging.getLogger(__name__). **Why:** print output from helper modules ended up in the JSON files that cron jobs redirect to disk, and a stray debug line made a 12 MB export unparseable in June 2026. **How to apply:** if you need output in a helper, return it to the caller or log at INFO. ruff T20 is enabled with per-file-ignores for **/cli.py; a PR that adds print elsewhere fails lint.

---
name: vendored-cachetools-copy-deleted
description: "The pre-fork vendored copy of cachetools 4.2.1 under vendor/ was deleted on 2026-01-12; nothing imports it any more."
metadata:
  node_type: memory
  type: reference
---

Before the fork was adopted, the repo carried a vendored copy of cachetools 4.2.1 under vendor/. It was deleted on 2026-01-12 once the last tool had been switched over. A few old branches still import it; rebase them instead of restoring the directory. If a traceback names vendor/cachetools, the branch is stale. The deleted tree can still be found in git history before that date.

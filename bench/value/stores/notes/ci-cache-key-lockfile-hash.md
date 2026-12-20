---
name: ci-cache-key-lockfile-hash
description: "The venv cache in CI is keyed on the sha256 of uv.lock plus the Python minor version; changing either rebuilds in about 90 s"
metadata:
  node_type: memory
  type: reference
---

CI caches the virtualenv at /var/cache/ci/venv-<key>, where key is the sha256 of uv.lock joined with the Python minor version. A lock change rebuilds in about 90 seconds; otherwise it restores in 4. Stale-cache symptoms are import errors for a package that is clearly in the lock; the fix is to delete the directory for that key, never the whole /var/cache/ci tree, which would also wipe the pip cache and slow every label. Old keys are pruned after 30 days by a Sunday cron.

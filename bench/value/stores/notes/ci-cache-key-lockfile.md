---
name: ci-cache-key-lockfile
description: "CI caches the pip wheel cache keyed on the hash of requirements/*.txt; this took the install step from 3 minutes to 20 seconds."
metadata:
  node_type: memory
  type: reference
---

The checks workflow uses actions/cache for ~/.cache/pip with the key pip-{os}-{hashFiles('requirements/*.txt')}. A lock refresh therefore invalidates it, and the first run after make lock takes about 3 minutes for installs, while later runs take 20 seconds. Restore keys fall back to the previous OS-level prefix so a partial hit still helps. The mypy cache is cached separately, keyed on the branch name, which gives 1 minute faster type checks. If a CI install behaves oddly, bump the CACHE_VERSION variable in the workflow.

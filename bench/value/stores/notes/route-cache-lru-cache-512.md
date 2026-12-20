---
name: route-cache-lru-cache-512
description: "The route lookup in tools/routes uses functools.lru_cache with maxsize 512 and no cachetools; it is cleared at each import run."
metadata:
  node_type: memory
  type: reference
---

The route lookup in tools/routes/lookup.py is wrapped in functools.lru_cache(maxsize=512). It does not use cachetools at all; its inputs are small strings and the process lives for one planning run, so a restart is the expiry. The cache is cleared explicitly at the start of each import run, because a postcode table update must not be hidden. It is the only cache in the planner.

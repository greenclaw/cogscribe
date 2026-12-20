---
name: redis-not-used-no-cache-server
description: "There is no Redis or memcached; caching inside tools is in-process, and a cache server was rejected on 2026-06-05"
metadata:
  node_type: memory
  type: reference
---

Nobody has to look for a Redis: there is none, and none is planned. Caching is in-process only. A shared cache server was proposed on 2026-06-05 for the rate lookups and rejected: the working set is under 20 MB, the tools restart often anyway, and a daemon would be one more thing to patch and monitor. Rejected (2026-06-05): shared Redis for tool caches - not worth a daemon for a 20 MB working set. Revisit if two tools start needing the same cache across processes.

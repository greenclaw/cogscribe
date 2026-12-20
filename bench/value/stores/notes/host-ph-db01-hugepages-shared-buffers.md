---
name: host-ph-db01-hugepages-shared-buffers
description: "ph-db01 has 16 GB RAM: shared_buffers 4 GB, effective_cache_size 11 GB, work_mem 16 MB; raise work_mem per session, not globally"
metadata:
  node_type: memory
  type: reference
---

ph-db01 has 16 GB RAM. Settings: shared_buffers 4 GB, effective_cache_size 11 GB, work_mem 16 MB, maintenance_work_mem 512 MB. Big one-off reports that sort millions of lines should `SET work_mem = '128MB'` in their own session, not raise the global value: with 40 pooled connections a global 128 MB could ask for far more than the box has. Huge pages stay off; the gain was under 2% when measured in 2026-06. Changes go through ops/postgres/postgresql.d/ and need only a reload except shared_buffers.

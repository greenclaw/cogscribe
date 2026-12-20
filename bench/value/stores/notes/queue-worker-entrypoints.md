---
name: queue-worker-entrypoints
description: "The queue worker has two entry points: ph-worker for long-running consumption and ph-worker-once for draining a single job during debugging."
metadata:
  node_type: memory
  type: reference
---

The worker package registers two console scripts. ph-worker runs the consume loop with logging to stderr as JSON. ph-worker-once takes a job id, runs exactly that job in the foreground with DEBUG logging and exits, without touching other pending jobs. When a job looks stuck, reproduce with ph-worker-once on a copy of the queue database (scp it from the host into /tmp first) rather than attaching to the live process. Job handlers live in worker/handlers/, one file per job kind, registered by a decorator.

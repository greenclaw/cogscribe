---
name: rejected-celery-migration
description: "Rejected 2026-06-18: moving the queue worker to Celery; the broker it needs is not allowed on depot hosts."
metadata:
  node_type: memory
  type: project
---

Rejected (2026-06-18): replace tools/qworker with Celery.
**Why:** Celery needs Redis or RabbitMQ and the depot hosts may only run what the security checklist lists; adding a broker means a new audit item. Our worker uses the existing Postgres table and ships in 600 lines.
**How to apply:** feature requests that Celery would give (cron, chords) are handled in qworker only when two tools need them; otherwise use a cron entry.

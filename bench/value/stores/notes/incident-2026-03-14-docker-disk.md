---
name: incident-2026-03-14-docker-disk
description: "On 2026-03-14 /var/lib/docker on ph-ci01 filled up and every CI job failed for about three hours"
metadata:
  node_type: memory
  type: project
---

On 2026-03-14 /var/lib/docker on ph-ci01 reached 100% and every CI job failed with 'no space left' for about three hours.
**Why:** build cache from nightly image builds was never pruned; 61 GB of dangling layers had piled up since January.
**How to apply:** a weekly `docker system prune -af --filter until=168h` runs Sundays 04:00 from cron on ph-ci01. If CI shows 'no space left' again, check `df -h /var/lib/docker` first, before touching the jobs themselves.

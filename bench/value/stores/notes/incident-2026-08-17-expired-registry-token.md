---
name: incident-2026-08-17-expired-registry-token
description: "On 2026-08-17 every image push failed because the registry token expired; rotation table did not list its expiry"
metadata:
  node_type: memory
  type: project
---

On 2026-08-17 all image-push jobs failed with 401 from registry.example.com. The deploy token had expired the night before.
**Why:** the token was created with a 12-month life and the date lived only in the creator's head.
**How to apply:** docs/ops/rotation.md now carries the expiry date of every token and a calendar reminder two weeks before. When creating any token with an expiry, write the date into that file in the same commit that stores the token.

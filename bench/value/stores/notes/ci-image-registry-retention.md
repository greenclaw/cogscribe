---
name: ci-image-registry-retention
description: "The container registry keeps the last 15 tags per image; older tags are deleted nightly, so pin by digest for rollbacks"
metadata:
  node_type: memory
  type: reference
---

The private registry at registry.example.com keeps only the 15 newest tags per image, pruned nightly at 03:10. At roughly 5 builds a week that is about three weeks of history. Older images are gone. A rollback past that horizon means rebuilding from the tag in git, which takes about 6 minutes. The deploy log records the image digest for every release, so a rollback inside the window should use the digest, not 'latest' or a branch tag, which moves. Base images are mirrored separately and never pruned.

---
name: rejected-split-monorepo
description: "Rejected 2026-02-03: splitting parcelhub into per-tool repositories; shared helpers and one CI matter more."
metadata:
  node_type: memory
  type: project
---

Rejected (2026-02-03): split parcelhub into one repository per tool.
**Why:** nine of fourteen tools import `common/`, versioning it separately would need a private package index we do not run, and one CI config is easier for a team of six.
**How to apply:** keep everything in the monorepo. Slow CI is solved with path filters, not with repository boundaries. Revisit only if the team passes about fifteen engineers.

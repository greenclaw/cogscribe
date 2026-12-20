---
name: incident-2026-06-24-wrong-db-host-script
description: "On 2026-06-24 a cleanup script ran against production instead of the scratch DB because the service name was inherited from the shell"
metadata:
  node_type: memory
  type: project
---

On 2026-06-24 a cleanup script meant for ph_restore_test ran against production and removed 800 test-tagged rows; no real data was lost because the filter was narrow.
**Why:** PGSERVICE=ph_prod was exported in the engineer's shell and the script used the environment default.
**How to apply:** ops scripts under ops/bin now require an explicit --target, print 'database: <name> on <host>' and wait 3 seconds before changing anything. Do not export PGSERVICE in a login profile.

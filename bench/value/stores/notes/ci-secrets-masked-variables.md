---
name: ci-secrets-masked-variables
description: "CI secrets live as masked variables in the CI settings, never in the repo; rotation list is in docs/ops/rotation.md"
metadata:
  node_type: memory
  type: reference
---

All CI secrets (registry token, deploy key, mail relay password) are masked variables in the CI project settings, injected only on protected branches. The rotation table in docs/ops/rotation.md lists each with owner and next rotation date, every 90 days; the registry token is next on 2027-01-10. A fork's pipeline gets none of them, so image push jobs skip with a warning there. If a job shows '[MASKED]' where you expect a value, check that the branch is protected before suspecting the variable.

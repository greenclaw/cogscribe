---
name: owner-deploy-scripts-priya
description: "Priya Raman owns scripts/deploy and is the release gate; nobody else pushes to the depot hosts."
metadata:
  node_type: memory
  type: reference
---

Priya Raman owns scripts/ (deploy, rollback, backup) and is the only person with write access to the depot hosts' release directory. A production release needs her approval comment on the PR plus a green main build. If she is away, Jun Hasegawa is the named deputy until 2026-12-31; after that the deputy is not yet decided.

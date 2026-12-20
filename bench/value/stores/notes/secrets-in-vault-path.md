---
name: secrets-in-vault-path
description: "Secrets are in the team vault under parcelhub/ci and parcelhub/depot; nothing secret goes in the repo, CI logs or notes."
metadata:
  node_type: memory
  type: reference
---

Secrets are kept in the team vault at the paths parcelhub/ci (pipeline) and parcelhub/depot (hosts). Access is requested from Priya. Never write a secret value into the repository, a PR, a CI log or a memory note; refer to the vault path instead. Rotation happens each quarter on the first Monday, and the rotation checklist is the runbook page "secrets".

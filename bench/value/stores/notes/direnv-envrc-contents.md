---
name: direnv-envrc-contents
description: "The repo ships .envrc.example: activates .venv, sets PYTHONPATH=., TZ=UTC and PH_ENV=dev; copy it and run direnv allow."
metadata:
  node_type: memory
  type: reference
---

Copy .envrc.example to .envrc and run direnv allow. It activates the .venv at the repo root, sets PYTHONPATH to the repo root so tools import as 'tools.x', sets TZ=UTC and PH_ENV=dev. TZ=UTC matters: until June 2026 developers ran in local time and a report test about month boundaries passed locally and failed on CI. PH_ENV=dev switches a few tools to the dev endpoints on example.com. .envrc is in .gitignore; never put real tokens in it, the keyring helper scripts/get_secret.sh is for that.

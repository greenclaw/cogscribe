---
name: data-dir-gitignored
description: "The data/ directory is gitignored and holds sample exports and local databases; fixtures that should be shared live in tests/fixtures instead."
metadata:
  node_type: memory
  type: reference
---

data/ at the repo root is ignored by git on purpose. Developers drop sample exports, local sqlite files and downloaded supplier feeds there. Anything real-looking must never be committed; fixtures for tests are hand-built and live under tests/fixtures. A pre-commit hook rejects staged files larger than 500 kB so an accidental add of a feed copy is caught. If you need to share a large sample with a colleague, put it on the team drive; the link goes in the ticket, not the repository.

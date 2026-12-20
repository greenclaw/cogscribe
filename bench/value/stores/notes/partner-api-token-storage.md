---
name: partner-api-token-storage
description: "Partner API credentials are read from the secret store at start; none belong in feeds/ configs or partner sample files."
metadata:
  node_type: memory
  type: feedback
---

Carrier and partner API credentials are loaded from the host secret store by `common/secrets.py`.

**Why:** a sample config committed in 2026-02 held a live Kestrel sandbox account, and we had to rotate it with their support.

**How to apply:** configs in `feeds/` use a key name, never a value; sample files under `tests/fixtures/` use the literal `EXAMPLE_TOKEN`. A pre-commit grep in `scripts/hooks/` blocks 32-character hex strings.

---
name: pt-204-push-disabled-batches-of-ten
description: "The partner pt-204 push was switched off on 2026-07-31 when the contract ended; it used batches of 10 and a separate token."
metadata:
  node_type: memory
  type: reference
---

The pt-204 partner push stopped on 2026-07-31, when the contract ended. It had sent batches of 10 records, which was all the partner's old endpoint would take, and used its own token stored under its own vault path. The configuration stays in tools/partners/pt204.toml with `enabled = false`; the code will be removed after the archive retention ends in 2027. Do not use its batch size as a model.

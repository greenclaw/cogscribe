---
name: brisa-sftp-key-rotation
description: "Brisa Freight rotates our SFTP key every March; the new public key is requested by mail two weeks before."
metadata:
  node_type: memory
  type: project
---

Brisa Freight requires the SFTP key for manifest uploads to be replaced each March.

**Why:** it is a clause of their security policy; in 2026-03 the old key expired with no warning and manifests failed for a day.

**How to apply:** two weeks before, mail ops@brisa.example.com for the rotation slot, generate the pair on the transfer host, and keep the old key until they confirm the new one works. The private key stays in the secret store, never in the repo.

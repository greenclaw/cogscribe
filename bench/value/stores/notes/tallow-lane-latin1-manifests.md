---
name: tallow-lane-latin1-manifests
description: "Tallow Lane Couriers claims UTF-8 in its manifest header but writes Windows cp1252; the ingest decodes cp1252."
metadata:
  node_type: memory
  type: reference
---

Manifests from Tallow Lane Couriers carry `# charset: utf-8` in the first line, but the bytes are Windows cp1252. Names such as 'Müller' arrive as a single 0xFC byte, which crashed the ingest in 2026-03. `feeds/tallow/read.py` decodes cp1252 and ignores the header. We told their integration lead, Paolo Reis, who agreed to fix it 'next quarter' twice; keep the workaround until a test file decodes cleanly as UTF-8.

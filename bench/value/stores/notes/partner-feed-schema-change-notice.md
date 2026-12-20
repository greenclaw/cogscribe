---
name: partner-feed-schema-change-notice
description: "Partners must announce column changes one week ahead; the Tallow Lane inserted column in 2026-06 broke labels for a morning."
metadata:
  node_type: memory
  type: feedback
---

Feed contracts now state that partners announce column changes at least a week ahead.

**Why:** Tallow Lane inserted a column in 2026-06 without notice and every postcode field read the city; 900 labels were unroutable.

**How to apply:** mappers in `feeds/*/map.py` must match columns by header name, not position. If a new partner offers only positional files, ask for a header row, and write the mapper test against the header.

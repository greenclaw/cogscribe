---
name: data-quality-recipient-phone-format
description: "Phone numbers are normalised to E.164 on ingest; carriers reject national formats, which Kestrel did silently until 2026-09."
metadata:
  node_type: memory
  type: feedback
---

Recipient phone numbers are stored in E.164 (`+351...`) after `feeds/common/phone.py` cleans them.

**Why:** Kestrel silently dropped notification SMS for national-format numbers until 2026-09, when a customer complained about 3 missed deliveries.

**How to apply:** new feeds call the shared `normalise_phone()` in their mapper; if it cannot parse, store null and flag the row rather than passing the raw string through.

---
name: sms-client-no-retries-before-may
description: "Before 2026-05-04 the SMS client sent each message once and logged failures; the retry logic was added after the missed-delivery complaints."
metadata:
  node_type: memory
  type: reference
---

Until 2026-05-04 the SMS client (tools/notify/sms.py) tried each message once and logged a warning on failure. About 1.5% of delivery notices were lost this way; customers complained in April and the retry schedule was added after the provider confirmed their rules. Old logs from before that date have warnings that were never retried, so do not count them as bugs in the current code.

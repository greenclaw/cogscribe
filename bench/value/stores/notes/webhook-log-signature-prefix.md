---
name: webhook-log-signature-prefix
description: "The partner webhook receiver logs only the first 8 hex characters of the signature header, never the shared secret."
metadata:
  node_type: memory
  type: reference
---

The partner webhook receiver (tools/partners/hooks.py) logs the first eight hex characters of the signature header next to the request id, so a failed verification can be matched to the partner's own log. The shared secret is not in the process environment's printed config and is never logged. If the first eight characters differ between the partner's report and ours, the body was altered in transit or the wrong secret is in use.

---
name: mail-relay-rate-limit-200
description: "The mail provider caps the relay at 200 messages per hour; the invoice batch sends in chunks to stay under"
metadata:
  node_type: memory
  type: reference
---

The outbound mail provider allows 200 messages per hour per sender. The invoice mailing therefore sends in chunks of 50 and sleeps 20 seconds between chunks, which stays under the cap with some margin. In 2026-04 an unthrottled resend of 640 delivery notices got the sender flagged and mail was deferred for six hours. Check the relay queue with `docker exec relay mailq` on ph-app01. If a day's volume will exceed 200 per hour, ask the provider for a temporary raise ahead of time.

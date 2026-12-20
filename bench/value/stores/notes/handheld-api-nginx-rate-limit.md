---
name: handheld-api-nginx-rate-limit
description: "nginx limits the handheld API to 20 requests per second per source IP, burst 40; depots share one NAT address"
metadata:
  node_type: memory
  type: reference
---

nginx on ph-app01 applies limit_req at 20 requests per second per source IP with burst 40 for the handheld API. The north and east depots sit behind one NAT address, and at shift start (06:00) when 30 handhelds sync at once they brush the limit and see 503s for a few seconds. Raising it was tried in 2026-08 and rejected: the 503s are harmless because the handheld client retries. The config is /etc/nginx/conf.d/handheld.conf; reload after edit, never restart.

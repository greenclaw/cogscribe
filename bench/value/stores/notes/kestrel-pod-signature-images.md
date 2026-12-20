---
name: kestrel-pod-signature-images
description: "Kestrel proof-of-delivery signature images are available for 90 days by API and cost 0.15 EUR each beyond 200 a month."
metadata:
  node_type: memory
  type: reference
---

Kestrel stores proof-of-delivery signature images for 90 days. The API returns them at `/v2/pod/<tracking>`; 200 a month are included and each further one costs 0.15 EUR. Support pulls them for disputes, and the count passed 200 in 2026-09 when one customer disputed 80 deliveries. `partners/kestrel/pod.py` caches the image in `pod_cache/`, so a repeat request is free. Images older than 90 days are lost, so export the ones belonging to open claims before then.

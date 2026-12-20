---
name: partner-pushes-ack-timeout
description: "Our status push to the Vela Isles partner waits 8 seconds for an HTTP 200; slower answers are recorded as failed and re-sent next cycle."
metadata:
  node_type: memory
  type: reference
---

`partners/vela/push_status.py` posts parcel status changes to the Vela Isles partner's endpoint and waits 8 seconds for a 200. The partner's server is slow at weekend nights; a timeout counts as failure and the row is sent again at the next 15-minute cycle, so they may see duplicates and have agreed to dedupe on `event_id`. Do not raise the timeout above 10 seconds: the job holds a database transaction while waiting.

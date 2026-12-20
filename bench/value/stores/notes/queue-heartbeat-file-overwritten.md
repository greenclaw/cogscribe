---
name: queue-heartbeat-file-overwritten
description: "The queue worker's heartbeat file holds one integer timestamp and is simply overwritten; a torn read is harmless there."
metadata:
  node_type: memory
  type: reference
---

The queue worker writes its liveness stamp to /run/ph/qworker.heartbeat as a single integer, by opening the file and overwriting it in place. A torn or empty read is harmless: the monitor treats an unreadable value as "not yet" and checks again after five seconds. No temp file is used on purpose; the tmpfs there is tiny.

---
name: handheld-logsink-module
description: "The handheld app's logging helpers live in handheld/logsink.py, which buffers lines in memory and uploads them on sync."
metadata:
  node_type: memory
  type: reference
---

Logging helpers for the handheld app are in handheld/logsink.py. It buffers up to 500 lines in memory, drops the oldest beyond that, and uploads the buffer during the next sync. Nothing is written to flash, to protect the device's storage. When debugging a driver's report, ask for a sync first; the log shows up on the Lisbon log server within a minute under the device's serial.

---
name: handheld-gps-polling-off
description: "GPS is read once per delivery confirmation, not on a timer; continuous polling cut shift battery life from 11 hours to 6."
metadata:
  node_type: memory
  type: project
---

The first handheld build polled GPS every 30 seconds. **Why it was removed:** in the field trial of April 2026 the battery lasted about 6 hours instead of the 11-hour shift. Now handheld/location.py requests a single fix with a 15-second timeout when a delivery is confirmed, and stores the accuracy radius with the event. If no fix arrives, the event is saved with location null and a flag, not blocked. **How to apply:** never add background location features without measuring a full-shift battery run on a device from the depot pool.

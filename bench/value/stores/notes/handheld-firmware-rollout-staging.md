---
name: handheld-firmware-rollout-staging
description: "Firmware 3.2 rolled out in three waves: 3 pilot units on 2026-10-12, one depot on 10-19, all 63 units by 10-30"
metadata:
  node_type: memory
  type: reference
---

Firmware 3.2 was pushed through MDM in three waves: 3 pilot units on 2026-10-12, the north depot (18 units) on 10-19, and all remaining reachable units (63 in total) by 10-30. Each wave waited at least 48 hours with no rise in the 5xx rate or 'upload failed' counts. The pilot found a battery-drain bug in the scan-light setting, fixed in 3.2.1 before wave two. Units on 3.1 remain only where MDM cannot reach them (14 units, see the legacy TLS note). Staged groups are named fw-pilot, fw-wave2 and fw-all in the MDM.

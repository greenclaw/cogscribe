---
name: handheld-firmware-rollout-oct
description: "All driver handhelds must be on firmware 7.3 by 2026-10-15; Ines tracks the per-depot count in a sheet."
metadata:
  node_type: memory
  type: project
---

Firmware 7.3 has to be on every driver handheld by 2026-10-15.
**Why:** the vendor ends security patches for 7.1 on that date and the insurance questionnaire asks for supported firmware.
**How to apply:** Ines Barros keeps the per-depot count in the sheet "Handheld fleet"; engineers only touch tools that report the firmware version. Do not schedule app releases on the days a depot is being upgraded (Lisbon 09-21, Porto 09-28, Faro 10-05).

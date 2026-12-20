---
name: handheld-min-font-18sp
description: "Handheld screens are 480x800; body text is never below 18sp and tap targets are 56 px, because drivers wear gloves."
metadata:
  node_type: memory
  type: reference
---

The handheld screens are 480x800 at density 1.5. Layout constants live in handheld/ui/theme.py: body text 18sp, headings 24sp, minimum tap target 56 px. These came from the March 2026 field trial, where drivers wearing winter gloves missed 30-px buttons about one in five times. Buttons that confirm a delivery sit at the bottom, away from the scroll area, and have 24 px spacing from the next control. Do not shrink anything to fit extra information; add a second screen instead.

---
name: kestrel-label-zpl-only
description: "Kestrel Express rejects PNG and PDF labels with error K-114; only 4x6 inch ZPL at 203 dpi is accepted."
metadata:
  node_type: memory
  type: reference
---

Kestrel Express's label endpoint returns K-114 for anything but ZPL II, 4x6 inch, 203 dpi. In 2026-05 someone added a PNG fallback for the dock 1 printer and every Kestrel label bounced for a morning. The renderer in `labels/render_kestrel.py` now refuses to emit other formats. If a new printer is 300 dpi, scale the ZPL with the `^PW` and `^LL` commands, not by rendering an image.

---
name: roster-font-cache
description: "Registering the TrueType font once per process cut roster printing from 2.1 s to 0.2 s per page; fonts are registered in pdf.py at import."
metadata:
  node_type: memory
  type: reference
---

Roster PDFs took 2.1 s per page because render_page() called pdfmetrics.registerFont for the TrueType face on every page, re-parsing the 700 kB font file. Moving registration to module level in tools/roster/pdf.py made it 0.2 s per page; a 40-page roster went from 84 s to 8 s (measured 14 July 2026). The same pattern, doing expensive setup inside a per-row function, was found in the badge generator and fixed the same day. Profile with cProfile -s cumtime before guessing.

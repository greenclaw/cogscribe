---
name: flaky-roster-pdf-test
description: "test_roster_pdf_pages compares page counts and was flaky on arm64 runners because font metrics differ by a pixel; it now checks row counts per page."
metadata:
  node_type: memory
  type: project
---

test_roster_pdf_pages asserted page count for a 110-name roster and failed one run in thirty on arm64 CI, because line wrapping of a long surname changed by a hairline of font metrics. **Why it changed (August 2026):** the test now renders with a fixed font and asserts on rows per page returned by the layout function, not on the PDF bytes. **How to apply:** do not assert exact page counts of rendered PDFs for names near a wrapping edge; test the layout function. If it flakes again, check the font file hash first.

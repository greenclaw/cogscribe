---
name: customs-cn23-description-limit
description: "Norvik's customs portal silently truncates the CN23 goods description at 60 characters; we trim to 56 plus an ellipsis."
metadata:
  node_type: memory
  type: reference
---

The Norvik customs portal cuts the CN23 goods description at 60 characters without any error, which once left a form reading 'Stainless steel thermos flask with bamboo l'. `customs/forms.py::goods_text()` trims to 56 characters on a word boundary and appends '...' so the truncation is visible to us first. Brisa's portal allows 90 characters, but we use the shorter limit everywhere for one code path.

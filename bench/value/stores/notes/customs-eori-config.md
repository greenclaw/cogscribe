---
name: customs-eori-config
description: "Customs forms print the company EORI from the CUSTOMS_EORI variable; forms printed blank for two days in March 2026 when it was unset."
metadata:
  node_type: memory
  type: project
---

`customs/forms.py` writes the sender EORI into box 2.1 from `CUSTOMS_EORI`.

**Why:** after the March 2026 server move the variable was missing, forms printed with an empty box for two days, and Norvik customs bounced 58 parcels.

**How to apply:** `customs/forms.py` now refuses to render when the value is empty; keep it that way and never default it to a placeholder string.

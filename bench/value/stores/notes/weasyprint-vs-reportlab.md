---
name: weasyprint-vs-reportlab
description: "Roster PDFs use reportlab; weasyprint looked nicer but needs pango/cairo packages the print host does not have and cannot get."
metadata:
  node_type: memory
  type: project
---

Roster PDFs are produced with reportlab's platypus. **Why:** weasyprint rendered the Jinja HTML beautifully in a spike on 11 May 2026, but it needs pango and cairo system packages, and the print host is a locked-down image where only pip packages are allowed. **How to apply:** HTML output stays for screen preview; anything sent to the printer goes through tools/roster/pdf.py. If the host image changes, the weasyprint spike branch (spike/weasy-roster) still works and halves the template code.

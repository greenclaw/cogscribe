---
name: roster-print-template-dir
description: "Roster printing templates live in tools/roster/templates, one Jinja file per paper size; A4 and Letter share a base."
metadata:
  node_type: memory
  type: reference
---

tools/roster/templates/ holds base.html.j2, a4.html.j2 and letter.html.j2. Both sizes extend base.html.j2 and only override the page margins and the number of rows per page (A4 holds 38 rows, Letter 34). The environment is created with StrictUndefined, so a typo in a variable name fails the print instead of leaving a blank cell. Name badges use a separate tools/roster/badges/ folder with its own 90x55 mm layout; do not add them to the page templates.

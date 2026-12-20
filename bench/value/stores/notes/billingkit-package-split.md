---
name: billingkit-package-split
description: "billingkit is split into model, calc, render and store; render must never import store, enforced by an import-linter contract."
metadata:
  node_type: memory
  type: reference
---

billingkit/ contains model.py (dataclasses), calc.py (totals and tax), render.py (PDF and HTML) and store.py (sqlite access). The direction is store -> model <- calc <- render. A contract in .importlinter forbids render importing store, because in February 2026 a render call quietly opened the database and made the PDF preview unusable offline. If you need data inside render, pass it in as an argument from cli.py. The linter runs inside make lint and takes about 2 seconds.

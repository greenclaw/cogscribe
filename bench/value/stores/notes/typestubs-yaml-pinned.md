---
name: typestubs-yaml-pinned
description: "types-PyYAML and types-requests are pinned in requirements/dev.in; CI runs mypy without --install-types to keep results stable."
metadata:
  node_type: memory
  type: reference
---

requirements/dev.in pins types-PyYAML==6.0.12.20250915 and types-requests==2.32.0.20250602. reportlab has no stubs, so mypy.ini sets ignore_missing_imports for it only (not globally). mypy runs without --install-types in CI because that flag fetched different stub versions between runs and produced new errors on unchanged code in April 2026. When you bump a stub, run mypy locally on billingkit first, which is the strict package; most surprises show up there.

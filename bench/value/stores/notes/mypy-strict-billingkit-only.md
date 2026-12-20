---
name: mypy-strict-billingkit-only
description: "mypy runs in strict mode on billingkit and in default mode elsewhere; widening strict to a package needs its error count at zero first."
metadata:
  node_type: memory
  type: project
---

mypy.ini has [mypy-billingkit.*] strict = True and a lenient default. **Why:** billingkit handles money and had three type-confusion bugs in 2025; the older tools have hundreds of untyped helpers and strict mode there would just breed type: ignore comments. **How to apply:** to graduate another package, add its section only after mypy --strict on it reports zero errors in the same PR. roster is next in line, with 19 errors left as of December 2026.

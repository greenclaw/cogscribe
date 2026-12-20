---
name: customs-hs-code-fallback
description: "The default HS code 6307.90 is allowed as a fallback only for the misc-textile category; other categories must fail."
metadata:
  node_type: memory
  type: feedback
---

Dana from customs compliance allows the generic code 6307.90 only for SKUs in the `misc-textile` category when the catalogue lacks a code.

**Why:** a blanket default in 2026-05 sent a battery pack declared as textiles, and Norvik held it for nine days.

**How to apply:** `customs/hs.py::resolve()` raises `MissingHsCode` for every other category; do not widen the fallback, add the code to the catalogue instead.

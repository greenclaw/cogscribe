---
name: conftest-tmp-store
description: "conftest.py defines store(tmp_path), a sqlite database with the billing schema loaded; use it instead of opening files in tests."
metadata:
  node_type: memory
  type: reference
---

tests/conftest.py provides store, a function-scoped fixture returning a Store bound to a fresh sqlite file under tmp_path with schema.sql applied (about 8 ms). A second fixture, seeded_store, adds 3 customers and 9 invoices defined in tests/seeds/basic.py. Both close their connection on teardown, which matters on CI because open handles made tmp cleanup fail on the macOS runner. Do not copy the schema loading into individual test modules; three copies already existed and were deleted in April 2026.

---
name: no-xdist-for-billing
description: "tests/billing runs serially: workers share one sqlite file in a legacy test, and xdist produced 'database is locked' about 1 run in 8."
metadata:
  node_type: memory
  type: project
---

tests/billing/ is marked with a module-level pytestmark = pytest.mark.xdist_group('billing'), and the Makefile runs it with --dist loadgroup. **Why:** test_legacy_import.py writes to a fixed file, data/legacy_test.db, and parallel workers collided with 'database is locked' on roughly one CI run in eight during March 2026. **How to apply:** do not remove the group marker until that test is moved to tmp_path (ticket parked, low priority). Other test folders run with -n 4 and finish in about 40 s.

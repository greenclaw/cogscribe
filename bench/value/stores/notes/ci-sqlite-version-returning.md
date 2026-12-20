---
name: ci-sqlite-version-returning
description: "The CI image's sqlite is 3.31; INSERT ... RETURNING needs 3.35, so code avoids it and uses cursor.lastrowid."
metadata:
  node_type: memory
  type: project
---

Ubuntu 20.04 on the self-hosted CI runner ships sqlite 3.31 and the handhelds have 3.22; RETURNING arrived in 3.35. **Why it matters:** a billing PR in May 2026 used RETURNING, passed on laptops with 3.43 and failed only on CI. **How to apply:** use cursor.lastrowid after INSERT, and fetch rows with a second SELECT inside the same transaction. tests/test_sqlite_features.py asserts sqlite3.sqlite_version_info on CI and lists unsupported features in comments. When the runner is upgraded (planned for early 2027) the restriction stays because of the handhelds.

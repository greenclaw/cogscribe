---
name: injected-clock-not-freezegun
description: "Tools take now= or --today and tests pass it; freezegun was removed because it broke sqlite3 timestamps and slowed collection."
metadata:
  node_type: memory
  type: feedback
---

Time-dependent functions take a now parameter (default None means datetime.now(UTC)). **Why:** freezegun slowed test collection by about 6 seconds and, in February 2026, froze the sqlite3 adapter in a way that made two billing tests pass only when run alone. **How to apply:** new code that needs the date accepts now= or a --today flag; tests call it with a literal datetime. Never import freezegun; it is not in the lock file anymore and a failing import will tell you.

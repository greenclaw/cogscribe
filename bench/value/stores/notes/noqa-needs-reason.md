---
name: noqa-needs-reason
description: "A '# noqa: CODE' without trailing text fails review; write the reason after a dash, and prefer per-file-ignores for whole files."
metadata:
  node_type: memory
  type: feedback
---

Every inline suppression carries a reason: '# noqa: B904 - re-raise hides the vendor traceback on purpose'. **Why:** in 2026 we found 31 bare noqa comments, and six pointed at code that had since been fixed; nobody could tell which were still needed. **How to apply:** when you add one, write the reason; when you touch a line that has one, check whether it is still needed (ruff RUF100 flags unused ones). For a whole file use per-file-ignores in pyproject.toml.

---
name: tools-namespace-packages
description: "tools/ is a namespace directory; adding __init__.py there breaks pytest rootdir detection and shadows same-named test modules."
metadata:
  node_type: memory
  type: feedback
---

Do not add __init__.py to tools/ itself; individual tools have their own. **Why:** with the file present, pytest in rootdir mode imported tests/test_cli.py from two tools under the same module name and failed with an 'import file mismatch' error in January 2026; it took a morning to find. **How to apply:** if you create a new tool folder, give it an __init__.py inside, never at tools/ level, and give test files unique names (test_billing_cli.py, test_roster_cli.py) instead of relying on packages.

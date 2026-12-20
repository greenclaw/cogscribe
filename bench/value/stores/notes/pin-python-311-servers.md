---
name: pin-python-311-servers
description: "Server tools target Python 3.11 (the host image ships it); the handhelds are held at 3.9, so shared code may not use match or tomllib."
metadata:
  node_type: memory
  type: project
---

Servers run 3.11, handhelds run 3.9 via the Android runtime. **Why:** the handheld runtime cannot be upgraded without re-certifying the scanner firmware, planned for 2027. **How to apply:** anything under tools/common/ imported by the handheld app must stay 3.9 compatible: no match statements, no X | Y type unions at runtime, no tomllib, no zip(strict=True). CI has a py39-compat job that byte-compiles tools/common and handheld/ with python3.9 -m compileall; ruff's target stays py311 for the rest.

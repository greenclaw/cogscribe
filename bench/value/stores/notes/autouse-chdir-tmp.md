---
name: autouse-chdir-tmp
description: "An autouse fixture changes into tmp_path for each test, so stray relative-path writes never land in the repo."
metadata:
  node_type: memory
  type: feedback
---

conftest.py has an autouse fixture that calls monkeypatch.chdir(tmp_path). **Why:** a roster test wrote output.pdf into the repo root and a later commit accidentally included 2 MB of PDF in February 2026. With the chdir, any relative write ends up in a temp folder that pytest removes. **How to apply:** if a test needs repo files, reference them through the FIXTURES constant (Path(__file__).parent / 'fixtures'), not a relative path. Tools that resolve paths against the current directory still work, since the test passes absolute arguments.

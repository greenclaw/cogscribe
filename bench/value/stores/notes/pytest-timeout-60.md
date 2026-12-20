---
name: pytest-timeout-60
description: "pytest.ini sets timeout = 60 using pytest-timeout (thread method on Linux); one hung test in August 2026 held CI for six hours."
metadata:
  node_type: memory
  type: project
---

pytest.ini sets timeout = 60 with timeout_method = thread. **Why:** in August 2026 a worker test waited on a queue forever after a handler change and the CI job ran for six hours until a person noticed, using up the runner. **How to apply:** slow tests that legitimately need more use @pytest.mark.timeout(180) and also carry the slow marker. If a test hits the limit, do not just raise the number: the stack dump pytest-timeout prints shows where it hung, which is nearly always a missing stub.

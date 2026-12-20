---
name: pytest-tmp-retention-one
description: "pytest.ini sets tmp_path_retention_count = 1 and policy failed; after the pytest 8 upgrade, /tmp on the CI runner filled up with old directories."
metadata:
  node_type: memory
  type: reference
---

After upgrading to pytest 8 in May 2026 the self-hosted runner's disk reached 100 percent in two weeks: pytest keeps the last three base temp directories by default, and the PDF tests write about 400 MB each run. pytest.ini now has tmp_path_retention_count = 1 and tmp_path_retention_policy = failed, so a passing run leaves nothing, and a failing run leaves its directory for inspection. If you debug locally and want the files, pass --basetemp=/tmp/ph-debug and delete it afterwards.

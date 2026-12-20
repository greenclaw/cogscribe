---
name: single-pyproject-extras
description: "The repo has one root pyproject.toml; each tool group is an optional-dependencies extra, so pip install -e .[billing] gets only what it needs."
metadata:
  node_type: memory
  type: reference
---

There is one pyproject.toml at the root. Extras named billing, roster, worker, reports and handheld list each group's runtime dependencies, and [dev] holds test and lint tools. Packages are discovered from tools/ and billingkit/ with setuptools' find with include patterns. Separate pyproject files per tool were tried in 2025 and made version bumps painful: 14 files had to agree. The version is one string in _version.py, read dynamically, and a release tags the whole repo.

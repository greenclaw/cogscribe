---
name: console-script-prefix-ph
description: "Every installed command starts with ph- (ph-billing, ph-roster, ph-worker); a test asserts the prefix and that no two scripts share a name."
metadata:
  node_type: memory
  type: reference
---

All console_scripts in pyproject.toml are prefixed ph-: ph-billing, ph-roster, ph-reports, ph-worker, ph-partners and so on. The prefix keeps them from clashing with system binaries (a bare 'report' once hid /usr/bin/report on the build host). tests/test_entrypoints.py reads the metadata and asserts both the prefix and uniqueness. When you rename a command, keep the old name for one release as a one-line shim that prints a deprecation notice to stderr and calls the new main().

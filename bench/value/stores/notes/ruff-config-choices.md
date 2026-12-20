---
name: ruff-config-choices
description: "ruff is configured for E, F, I, B, UP and T20 with line length 100; B008 and E501 on generated files are ignored."
metadata:
  node_type: memory
  type: reference
---

pyproject.toml selects ruff rules E, F, I (import sorting), B (bugbear), UP (pyupgrade, target py311) and T20 (no print). Line length is 100. B008 is ignored because argparse defaults and a few dataclass factories trip it; E501 is ignored under tools/depot/generated/. T20 is relaxed with per-file-ignores for cli.py modules, where print is the output. Ruff replaced flake8, isort and pyupgrade in March 2026; make lint now finishes in 9 seconds instead of 41.

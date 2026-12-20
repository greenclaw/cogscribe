---
name: cli-lazy-imports
description: "Heavy imports (reportlab, jinja2) moved inside functions; ph-roster --help dropped from 900 ms to 120 ms."
metadata:
  node_type: memory
  type: project
---

Python -X importtime showed ph-roster --help spending 780 ms importing reportlab and jinja2 at module level. They are now imported inside the render functions, and --help takes 120 ms. **Why:** the shell completion script and the cron wrapper call --help and --version often, and the depot staff noticed the lag. **How to apply:** in cli.py modules import only argparse and light helpers at the top; ruff's PLC0415 is not enabled, so reviewers watch for it. Check with python -X importtime -m tools.roster.cli --help 2>&1 | sort -t'|' -k2 -n | tail.

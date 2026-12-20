---
name: env-var-prefix-ph
description: "Tool-specific environment variables start with PH_ plus the tool name (PH_ROSTER_FONT_DIR); tests/test_env_names.py greps the source for others."
metadata:
  node_type: memory
  type: reference
---

Any environment variable read by repo code is named PH_<TOOL>_<NAME>, for example PH_ROSTER_FONT_DIR or PH_WORKER_DB. Generic names like FONT_DIR collided with system variables on the print host in 2025. Variables are read in one function per tool (load_env() in its cli.py), not scattered through the modules. tests/test_env_names.py scans the sources for os.environ and os.getenv uses and fails for names without the prefix, except TZ, HOME and PATH. The documented list is generated into docs/env.md by make docs.

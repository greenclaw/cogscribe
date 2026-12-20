---
name: json-logging-formatter
description: "tools/common/logjson.py provides a stdlib logging formatter emitting one JSON object per line with tool, level and elapsed_ms fields."
metadata:
  node_type: memory
  type: reference
---

Server-side tools call setup_logging(tool_name) from tools/common/logjson.py. It installs a stdlib logging handler that writes one JSON object per line: ts (UTC, ISO), level, tool, msg, and elapsed_ms measured from process start. Extra keys passed with logging's extra= are merged in at top level. We chose it over structlog in 2026 because it is 40 lines and adds no dependency. Handhelds use a separate plain-text rotating log instead; see the handheld logging note.

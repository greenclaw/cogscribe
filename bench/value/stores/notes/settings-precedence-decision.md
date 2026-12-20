---
name: settings-precedence-decision
description: "Decided precedence for load_settings(): APP_<NAME> env > config.local.ini > config.ini, for every setting"
metadata:
  node_type: memory
  type: project
  originSessionId: d30c76f5-9554-4f66-b660-274b92a8c868
  modified: 2026-12-20T14:33:05.040Z
---

Settings resolve with one precedence everywhere: environment variable `APP_<NAME>` (APP_TIMEOUT, APP_LOG_LEVEL, later APP_MAX_RETRIES once a retry budget is added) wins, then `config.local.ini` beside the checked-in file, then `config.ini` defaults. `load_settings()` reads all three layers for every setting, and any new setting follows the same lookup from day one.

**Why:** The sync box ran the Friday (2026-06-18) backlog at timeout 10 because its loader read only config.ini, ignoring config.local.ini (30) and APP_TIMEOUT=45 from deploy/sync.env. The rest of the fleet already follows this convention.

**How to apply:** New settings go in `config.ini` plus the `SETTINGS` table in `settings.py`; don't add ad-hoc lookups that skip a layer. Implemented in `settings.py` with tests in `test_settings.py`.

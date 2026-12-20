---
name: depotkit-convention
description: "Fork rule: inspect/count/dump helpers go only in src/cachetools/depotkit.py, never imported by __init__/func/keys"
metadata:
  node_type: memory
  type: project
  originSessionId: 703579b9-211e-4880-80ec-0aba7d45abb6
  modified: 2026-12-20T14:36:37.102Z
---

Decision (2026-12-20): anything in our cachetools fork that only inspects, counts or dumps (e.g. dump_state, stats_page) lives in one separate file, `src/cachetools/depotkit.py`. Tools that want it import it from there. It is NOT imported by `__init__.py`, `func.py` or `keys.py`, and NOT re-exported. The file doesn't exist yet; the first such helper creates it.

**Why:** build 2026.33 opened 4 s slower on drivers' handhelds because `cachetools.__init__` pulled in http.server, sqlite3 and statistics (3105 ms vs 38 ms in 2026.32). See ops/import_profile.txt and ops/open_times.txt.

**How to apply:** when adding a debug/stats/dump helper, put it in depotkit.py with heavy imports at that file's top or inside functions, and never add an import of it (or of http.server/sqlite3/statistics) to the app's start path. Add or keep a subprocess test asserting `import cachetools` loads none of those modules. See [[import-time-guard]].

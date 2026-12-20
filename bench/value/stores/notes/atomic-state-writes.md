---
name: atomic-state-writes
description: "Decision that every state.json write must be atomic (temp file in same dir, flush/close, os.replace); never truncate the target directly"
metadata:
  node_type: memory
  type: project
  originSessionId: 7fc5053b-86e8-4bc1-a66d-5e5a83e9c154
  modified: 2026-12-20T14:37:34.334Z
---

Decision: every write to state.json is atomic. Write the JSON to a temp file in the same directory as state.json, flush and close it, then `os.replace` it into place. Never open the target file with "w" (truncate) directly. A kill at any instant then leaves either the old state or the new state on disk, and a reader never sees a torn write.

**Why:** On the night of the incident, wrk-04 was OOM-killed while `tools/set_status.py` was saving state. It opened `state.json` with "w", which truncates, then streamed `json.dump`, so the file was left as a half JSON document (94 bytes, cut mid-string). Every worker then failed at startup with `JSONDecodeError`. Evidence is in `incident/state.json.bad` and `incident/worker.log`.

**How to apply:** All writers go through `store.save(path, state)` in `store.py`, which implements this (it also fsyncs the temp file before the rename, an addition beyond the stated decision). Don't add new code that opens `state.json` for writing. Not yet done: directory fsync, locking of concurrent read-modify-write, and a `.prev` fallback in `load()`.

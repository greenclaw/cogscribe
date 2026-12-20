---
name: saved-state-format-jsonl
description: "Decision on handheld/depot saved-state format: JSON Lines of [key, value], no pickle, no single JSON document"
metadata:
  node_type: memory
  type: project
  originSessionId: 79a3c1a9-cddc-407e-848e-3c694577ba14
  modified: 2026-12-20T15:01:37.142Z
---

Saved state for the depot handhelds is text with one JSON array `[key, value]` per line and nothing else (no header, no footer). Pickle is banned, and so is one big JSON document.

**Why:** Incident of Oct 2026. Unit 22 (image 41 update): pickle referenced `depot.models.Tariff`, which was split into `depot.pricing`/`depot.routes`, so the state was unreadable and discarded (11 units hit). Unit 31: a single JSON document was cut off by power loss mid-write (2,960 of 3,104 tariffs written), unparseable, discarded (2 units hit on Monday without an update). With one array per line, every complete line survives.

**How to apply:**
- The loader parses each line independently and skips unparseable lines (not only the last, since garbage can appear mid-file). It counts and logs the skips. It quarantines the file as `.corrupt` and starts empty only if nothing is readable.
- Keys must be JSON-native (strings, or lists converted back to tuples). The last line for a key wins. Deletes use a tombstone such as `[key, null]`.
- Any schema version must live inside the records (for example a reserved key `["__schema", N]`), since "nothing else" rules out a header. This was flagged to the user and is still undecided.
- Compaction or rewrite goes to a temp file, then fsync, then rename. Appends are one write of whole lines followed by fsync.
- Logs are in incident/unit_22.log and incident/unit_31.log. The unit_22 pickle and unit_31 json may still be recoverable if they weren't deleted.

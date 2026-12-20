---
name: nfc-normalize-before-counting
description: Decision that all word counting over docs/ must NFC-normalize text before tokenizing
metadata:
  node_type: memory
  type: project
  originSessionId: 055093bb-7062-4dbf-93c1-8748ac7a81c2
  modified: 2026-12-20T14:34:57.216Z
---

Every text is passed through `unicodedata.normalize("NFC", …)` before tokenising, so decomposed spellings (e + U+0301) collapse into the composed form (é, U+00E9). The glossary (`published/glossary.txt`) is regenerated with NFC, and any word counting over `docs/` does the same from now on.

**Why:** `docs/archive_note.txt` (restored from an archive) was NFD while other docs were NFC, so `café` appeared as two glossary entries with different counts and the editor bounced it.

**How to apply:** Use `glossary.py` in the repo root (`tokens()` / `count_docs()`) for any counting over `docs/`; don't write a new counter without NFC. It also casefolds and asserts no duplicate keys after NFC. Accent-folding (the/thé) is a separate, deliberate choice, not part of this.

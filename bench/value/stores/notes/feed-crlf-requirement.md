---
name: feed-crlf-requirement
description: Fulfilment feed export.csv must use CRLF terminators; byte-check after any exporter change
metadata:
  node_type: memory
  type: project
  originSessionId: 2c8ef891-8feb-4e08-b955-a0e88c8c27a2
  modified: 2026-12-20T14:04:12.333Z
---

export_orders.py must write export.csv with CRLF on every line (open with newline='', join with \r\n), not the platform default.

**Why:** Meridian Fulfilment intake (ticket 5541) silently dropped the 2026-06-02 export because it had bare LF; no error was raised.
**How to apply:** Whenever export_orders.py changes, run `python3 -I partner/check_feed.py` on a generated export.csv and confirm it says accepted (and `od -c` shows `\r\n`).

---
name: handheld-crash-dump-upload
description: "Unhandled exceptions on the handheld write crash_<timestamp>.txt in files/crashes and upload with the next sync; the server keeps 30 days."
metadata:
  node_type: memory
  type: project
---

handheld/crash.py installs sys.excepthook so any unhandled exception writes crash_YYYYmmdd_HHMMSS.txt (traceback, app version, free storage, last 20 log lines) into files/crashes/. The next successful sync uploads and deletes them; the server keeps them for 30 days in the support share. **Why:** drivers rarely report crashes, and before this hook in August 2026 a startup crash on two devices went unseen for nine days. **How to apply:** when you add state to the app, consider whether it should appear in the dump, but never put customer names there.

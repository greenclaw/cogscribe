---
name: python-309-handheld-runtime
description: "The handhelds run Python 3.9 on Android 9 through the Chaquopy runtime; stdlib ssl is present but sqlite is version 3.22."
metadata:
  node_type: memory
  type: reference
---

The handheld app runs on Android 9 devices with Python 3.9 provided by Chaquopy. Things that differ from servers: sqlite is 3.22 (no RETURNING, no window functions beyond the basics, no UPSERT with excluded in some forms), there is no /tmp so use the app's files dir, the locale is C, and threads can be suspended when the screen turns off. Check tests/stubs/ for what is faked on a laptop. Anything touching the filesystem should take the base directory from handheld/paths.py.

---
name: handheld-excluded-from-mypy
description: "handheld/ is excluded from mypy: Chaquopy's java and android modules have no stubs, and writing them cost more than the bugs they would catch."
metadata:
  node_type: memory
  type: project
---

mypy.ini excludes handheld/ except handheld/events.py and handheld/outbox.py, which are plain Python and checked in default mode. **Why:** the java and android.* modules come from Chaquopy at runtime and have no stubs; a spike in June 2026 to write them took two days and covered a fraction of the calls. **How to apply:** keep Android-facing code thin and in handheld/platform/ so the logic stays in the checked modules. If you add pure-Python modules, list them in the include section of mypy.ini.

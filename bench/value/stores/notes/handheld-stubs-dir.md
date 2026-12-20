---
name: handheld-stubs-dir
description: "tests/stubs/ contains minimal fakes for the android and java modules; the handheld marker adds this directory to sys.path."
metadata:
  node_type: memory
  type: reference
---

The handheld app imports Chaquopy's java and android.* modules, which do not exist on a laptop. tests/stubs/ contains tiny replacements: android/content.py (Intent, with putExtra and getStringExtra), android/os.py (a Handler that runs callbacks immediately) and java/io.py (File over pathlib). An autouse fixture in tests/handheld/conftest.py puts the folder on sys.path only for tests marked handheld. It is intentionally not a full emulator: anything involving threads or the screen lifecycle needs the real device from Tobias.

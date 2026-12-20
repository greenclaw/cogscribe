---
name: pytest-markers-slow
description: "Markers: slow (over 2 s), handheld (needs the emulator stubs) and net (denied by default); CI runs -m 'not slow' on pull requests."
metadata:
  node_type: memory
  type: reference
---

pytest.ini declares three markers. slow marks tests over 2 seconds (roughly 22 tests, mostly PDF rendering); handheld marks tests that need the stub Android modules in tests/stubs/; net marks tests that may open sockets, which are otherwise blocked by pytest-socket. Pull requests run 'not slow' (about 70 s), the nightly job runs everything (about 5 min). Strict markers are on, so a misspelled marker fails collection instead of silently selecting nothing.

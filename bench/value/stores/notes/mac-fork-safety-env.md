---
name: mac-fork-safety-env
description: "On macOS, queue worker tests that fork crash unless OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES is set; the Makefile exports it for make test."
metadata:
  node_type: memory
  type: reference
---

On macOS 14 and later, tests/worker/test_fork.py crashed with 'objc[...]: +[__NSCFConstantString initialize] may have been in progress in another thread when fork() was called'. The Makefile now exports OBJC_DISABLE_INITIALIZE_FORK_SAFETY=YES for the test targets. If you run pytest directly in an IDE, add the variable to the run configuration. Linux and CI are unaffected. The proper fix, using spawn instead of fork in worker/pool.py, is parked until the worker moves off multiprocessing.

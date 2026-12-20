---
name: shiv-zipapp-worker
description: "The queue worker deploys as a single shiv zipapp (about 9 MB) built in CI, instead of a venv per host."
metadata:
  node_type: memory
  type: project
---

CI builds dist/ph-worker.pyz with shiv, entry point worker.cli:main, Python 3.11 shebang. **Why:** the three worker hosts used to have hand-maintained venvs, and in April 2026 one drifted by a minor library version and produced a different job result. A single artifact removes that class of drift. **How to apply:** to test locally, build with make worker-pyz and run ./dist/ph-worker.pyz --version. Native extensions are avoided in the worker extra, so the same pyz works on every host.

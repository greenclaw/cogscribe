# Third-party material

**agent-memory-bench**, https://github.com/GiulioDER/agent-memory-bench, commit f460123bf7cc951bf09af8ccb37135d365c42211,
Apache License 2.0 (`LICENSE-agent-memory-bench`). Copied:

- `tasks/{ts,xs}-*`: prompt, start files, checker, reference solutions, earlier-session prompts and staged files
- `oracles/{ts,xs}-*`: the checkers' hidden inputs
- `harness/checker_run.py`, `harness/process_capture.py`

Changes: left out are the planted wrong facts, damage detectors, the `damaged_*` solutions and calibration notes. In
`checker_run.py` one import is replaced by a copy of the constant it imported, and a comment turns off two code-scan rules on one call
(they warn about Python before 3.6; this project requires 3.11). Everything else is byte for byte.

**cachetools**, https://github.com/tkem/cachetools, commit e1d6511a04d61a819c61691965b5bbdc7511418c, MIT License. Not copied
into this repository: the Dockerfile fetches it, without its history, CI files and agent instructions.

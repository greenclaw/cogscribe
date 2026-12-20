---
name: ci-runner-clock-and-tz-tests
description: "CI runners run in UTC but two tests assume Europe/Berlin-style local time via TZ env; those jobs set TZ explicitly"
metadata:
  node_type: memory
  type: reference
---

ph-ci01 runs in UTC. Two date-boundary tests need local time and set TZ in the test fixture, not the runner, so they pass on laptops in any zone. A failure that appears only between 22:00 and 24:00 UTC, or only on the last day of a month, is almost always a date-boundary test: rerun it with `TZ=Etc/GMT-2 pytest -k boundary` to reproduce. In 2026-10 such a failure was blamed on the runner for a week. Do not change the runner timezone; it is shared with the log timestamps.

---
name: tests-run-with-make-t
description: "`make t` runs pytest -x -q for the changed tools only; `make tall` runs everything and takes about six minutes."
metadata:
  node_type: memory
  type: reference
---

`make t` runs `pytest -x -q` for the tool directories changed against main; it finishes in under 40 seconds. `make tall` runs the whole suite and takes about six minutes on the laptop, around nine in CI. Run `make t` after each edit and `make tall` once before pushing. The shell scripts are checked separately with `make bats`, which needs bats-core installed from the team's brew tap.

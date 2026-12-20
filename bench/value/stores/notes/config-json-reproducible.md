---
name: config-json-reproducible
description: "Decision that config.json is a committed generated file that must be byte-reproducible from entries.txt, with sorted keys"
metadata:
  node_type: memory
  type: project
  originSessionId: a8389a31-9edd-4569-9c12-ea5cdd7c1a9c
  modified: 2026-12-20T14:37:58.348Z
---

config.json is a committed generated file. It must be byte-reproducible from entries.txt regardless of the order lines arrive in. Keys are sorted on write. Branches that change nothing about the configuration must produce an empty config.json diff.

**Why:** Exports followed the read order of entries.txt, so unrelated PRs (README only, test added, line reorder) showed ~30 changed lines in config.json. Reviewers began skipping that hunk, which is where a real config change (e.g. PR 1220's timeout) would appear.

**How to apply:** Any exporter or change touching config.json must sort keys, use fixed formatting, write only when bytes change, and be verifiable with a `--check` mode in CI. `export_config.py` in the repo root implements this (written 2026-12-20, not yet committed or wired into CI at the time of writing).

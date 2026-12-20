---
name: gzip-level-nightly-archive
description: "Nightly archives use gzip level 3: level 9 saved 6 percent more space but took 4.5 times longer on the 1-core backup host."
metadata:
  node_type: memory
  type: reference
---

scripts/archive_nightly.sh compresses the day's exports with gzip -3. Measured on 14 October 2026 against a 380 MB sample: level 3 gave 61 MB in 11 s; level 6 gave 58 MB in 19 s; level 9 gave 57 MB in 49 s. The backup host has one core and the window before the first pick-up is tight, so the extra savings were not worth it. Keep level 3 unless the host is replaced. Using zstd was considered but the restore tooling at the depot only knows gzip.

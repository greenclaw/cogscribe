---
name: tracking-numbers-ten-digits-before-february
description: "Until 2026-02-09 the carrier API issued 10-digit tracking numbers; since then 12 digits, and old rows stay as they were."
metadata:
  node_type: memory
  type: reference
---

Until 2026-02-09 the carrier's API issued 10-digit tracking numbers; from that day it issues 12 digits, and the old ones remain valid for lookups. Archive tables hold both lengths and were not migrated. The matcher in tools/track.py accepts either (`\d{10}|\d{12}`). Anything older than the cut-over that is longer than 10 digits is a data error, not a new format.

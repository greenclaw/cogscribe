---
name: orderfeed-module-layout
description: "tools/orderfeed splits into fetch.py, normalize.py and emit.py; only emit.py writes to disk, so tests stub one function."
metadata:
  node_type: memory
  type: reference
---

tools/orderfeed/ has three modules. fetch.py pulls the supplier XML into memory, normalize.py turns it into plain dict rows (no I/O, no clock), and emit.py is the only module that opens files. A fourth file, cli.py, wires them with argparse. When a bug report says the feed is wrong, run normalize.py against the saved XML in tests/fixtures first; in the 2026 incidents the fault was in normalize.py every time, never fetch.py. Keep new helpers pure and put them in normalize.py.

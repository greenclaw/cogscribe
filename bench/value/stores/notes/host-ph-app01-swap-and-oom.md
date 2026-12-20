---
name: host-ph-app01-swap-and-oom
description: "ph-app01 has 8 GB RAM and 2 GB swap; the OOM killer took the report job twice in 2026, both times during the month-end run"
metadata:
  node_type: memory
  type: reference
---

ph-app01 has 8 GB RAM and a 2 GB swapfile. The kernel OOM killer took the reporting job on 2026-03-31 and 2026-06-30, both month-end, when the report loads a full month of lines into memory. Since July the month-end job is started through `systemd-run -p MemoryMax=5G`, so it dies by itself with a clear error instead of dragging the nginx workers down with it. Upgrading RAM was quoted at a few euros a month and is on the list for 2027.

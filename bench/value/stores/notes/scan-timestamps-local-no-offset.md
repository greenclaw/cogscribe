---
name: scan-timestamps-local-no-offset
description: "Handheld scans carry Lisbon local time with no UTC offset; ingest attaches Europe/Lisbon, so DST nights overlap."
metadata:
  node_type: memory
  type: reference
---

Handheld scan files carry local time of the Porto-side warehouse without an offset. `scans/ingest.py` attaches Europe/Lisbon. On the autumn clock change the hour 01:00 to 02:00 occurs twice and we cannot tell which scans are which, so the ingest marks them `ambiguous=1` and uses the later reading. Nobody has fixed the firmware; the vendor says an offset field arrives in release 4.2, planned for 2027.

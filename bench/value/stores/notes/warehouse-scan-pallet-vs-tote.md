---
name: warehouse-scan-pallet-vs-tote
description: "Scan type P marks a pallet and T a tote; a pallet scan fans out to every tote on it through the pallet_contents table."
metadata:
  node_type: memory
  type: reference
---

The handheld scan record has a `type` column: `T` for a single tote, `P` for a pallet. `scans/ingest.py` expands a P scan into one scan per tote listed in `pallet_contents` at that moment. Late pallet content updates therefore produce wrong history for earlier moves, so ops freezes content when a pallet is closed. About 11% of scan rows are fan-out rows; reports that count scans should filter `derived = 0` for true handheld events.

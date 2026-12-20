---
name: brisa-freight-pickup-cutoff
description: "Brisa Freight collects weekdays with a 16:40 cutoff and Saturdays with 11:15; later scans roll into the next manifest."
metadata:
  node_type: memory
  type: reference
---

Brisa Freight's driver leaves dock 2 at 16:40 on weekdays and 11:15 on Saturdays. The manifest job (`partners/brisa/manifest.py`) cuts at those times by scan time, not by order time. A parcel scanned at 16:41 goes into tomorrow's file and the customer sees a one-day slip. Ops asked us in 2026-03 to keep the cutoff in `carriers/cutoffs.yaml` rather than hard-coded, so a holiday schedule can be swapped in. Brisa does not collect on 2026-12-25 or 2027-01-01.

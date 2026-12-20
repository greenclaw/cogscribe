---
name: tallow-lane-weekend-manifests
description: "Tallow Lane sends no Saturday or Sunday manifest; Monday's file carries three days of parcels with the date of the weekday."
metadata:
  node_type: memory
  type: reference
---

Tallow Lane Couriers produces no manifest on Saturday or Sunday. The Monday file contains everything from Friday afternoon through Sunday, all stamped with Monday's date. Dated reports would show a spike on Mondays and a hole on weekends unless `feeds/tallow/read.py` spreads rows using the `picked_at` column. Do not trust the file date. The Monday file arrives about 06:40 and is typically three times larger than the other days.

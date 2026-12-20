---
name: norvik-pickup-point-lookup
description: "Pickup points are fetched from Norvik's points API daily at 03:10 and stored in pickup_points.sqlite; stale data is up to 24 hours old."
metadata:
  node_type: memory
  type: reference
---

`partners/norvik/points.py` downloads the pickup point list at 03:10 every day into `pickup_points.sqlite`. The checkout picks the closest three by postcode distance. Closures happen mid-day and we only learn at the next refresh, so a customer may be offered a point that has just shut; Norvik then redirects to the next point and mails the customer. About 0.3% of parcels hit this. Do not poll more often: the API caps us at 10 full downloads a month.

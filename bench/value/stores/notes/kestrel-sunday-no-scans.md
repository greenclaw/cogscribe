---
name: kestrel-sunday-no-scans
description: "Kestrel Express makes no scans on Sundays, so a parcel in transit over Sunday is not delayed."
metadata:
  node_type: memory
  type: reference
---

Kestrel Express hubs run no scanning on Sundays. Parcels handed over Saturday afternoon show no events until Monday morning, which looked like a 40-hour stall to support in 2026-02 and generated 22 needless tickets. The late-parcel logic in `reports/late.py` skips Sundays for Kestrel through the `carrier_calendar` table. Their public tracking page shows 'in transit' throughout; do not tell customers a delay has occurred before Monday noon.

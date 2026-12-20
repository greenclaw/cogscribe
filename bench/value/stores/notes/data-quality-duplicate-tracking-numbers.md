---
name: data-quality-duplicate-tracking-numbers
description: "Kestrel recycles tracking numbers after about 14 months; the parcel table keys on (carrier, tracking, created_year)."
metadata:
  node_type: memory
  type: reference
---

Kestrel Express reuses tracking numbers roughly 14 months after issue. In 2026-11 a lookup for a number from 2025-09 returned a parcel from 2026-11, and support told a customer the wrong status. The `parcels` table now uses the key (carrier, tracking, created_year) and tracking lookups in `reports/track.py` take a date window. Brisa and Norvik numbers are unique in our history so far, but the same key is used for all carriers.

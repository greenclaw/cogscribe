---
name: address-geocode-confidence-cutoff
description: "Geocoded addresses with confidence under 0.62 go to manual review; the cutoff was fitted on 4,000 hand-checked addresses."
metadata:
  node_type: memory
  type: reference
---

addrcheck returns a geocode confidence between 0 and 1. Below 0.62 the parcel goes to the manual review queue instead of printing a label. The cutoff came from comparing 4,000 hand-checked addresses in 2026-05: at 0.62 the false-accept rate was under 0.5% and review volume about 2% of parcels. The value is `GEO_MIN_CONF` in `addrcheck/settings.py`. Rural postcodes cluster just under it; ops knows this and clears them quickly.

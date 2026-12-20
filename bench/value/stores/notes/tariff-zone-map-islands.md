---
name: tariff-zone-map-islands
description: "Postcodes starting 98 (Vela Isles) are tariff zone 7 for every carrier, with a flat 4.20 EUR island add-on."
metadata:
  node_type: memory
  type: reference
---

`tariffs/zones.csv` places every postcode starting with 98 (the Vela Isles) in zone 7, whatever the carrier says. Brisa and Norvik both add an island surcharge, so we show a flat 4.20 EUR add-on at checkout rather than per-carrier values; the small difference is absorbed. Kestrel does not serve zone 7 at all, which `carriers/select.py` knows from `zones.csv`. A 2026-03 attempt to price per carrier was reverted after checkout totals changed during payment.

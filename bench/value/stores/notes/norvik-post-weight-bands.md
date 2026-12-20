---
name: norvik-post-weight-bands
description: "Norvik Post bills in 500 g bands up to 5 kg and 1 kg bands above; our tariff loader rounds up the same way."
metadata:
  node_type: memory
  type: reference
---

Norvik Post prices by weight band: 500 g steps up to 5 kg, then 1 kg steps up to 20 kg. A 5.01 kg parcel is billed as 6 kg, which surprised finance in 2026-02 when our estimate used the exact weight. `tariffs/norvik.csv` stores the band upper bound and `tariffs/lookup.py::band_for()` rounds up before the lookup. Anything over 20 kg is not sold as a parcel by Norvik; those go to Brisa pallet service instead.

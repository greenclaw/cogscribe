---
name: norvik-invoice-csv-columns
description: "Norvik's monthly invoice CSV has the columns tracking, band_kg, base_cents and addon_cents; the add-on column mixes fuel and island fees."
metadata:
  node_type: memory
  type: reference
---

Norvik's monthly invoice CSV has four columns that matter: `tracking`, `band_kg`, `base_cents` and `addon_cents`. The add-on column lumps fuel and island fees together, so reconciliation has to compute the expected add-on from our tariff rather than compare it with a single fee. The file arrives on the 3rd working day of the month at partner time 09:00. A 2026-09 file held 14 lines with a negative addon_cents, which are credits, not errors; the loader treats them as credit rows.

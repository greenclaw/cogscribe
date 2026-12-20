---
name: customs-value-threshold-150
description: "Parcels with declared value under 150 EUR to the partner island region still need a CN22 short form; over 150 EUR need the full CN23."
metadata:
  node_type: memory
  type: reference
---

For shipments leaving the customs union, `customs/forms.py` picks the form by declared value: up to 150 EUR a CN22 short form, above that the full CN23 with a commercial invoice attached. The threshold is read from `customs/rules.yaml`; the island region partners (Vela Isles) set it at 150, and the mainland carrier flows use 300. A parcel with mixed content takes the higher form. The value is the goods total excluding postage, which support often gets wrong.

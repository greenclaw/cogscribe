---
name: kestrel-weight-rounding-quirk
description: "Kestrel rounds parcel weight up to the next 250 g when it re-weighs at the hub; invoices can exceed our estimate by one band."
metadata:
  node_type: memory
  type: reference
---

Kestrel Express weighs parcels again at its hub and rounds up to the next 250 g. A parcel we label at 1.01 kg is invoiced at 1.25 kg, which can land in a higher price band. Our quote adds a safety margin of 40 g for packaging variance, from a 2026-04 audit of 1,200 parcels. Disputes over re-weigh are accepted only with a photo of the scale; they are rarely worth the effort below 1 EUR.

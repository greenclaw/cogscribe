---
name: kestrel-undeliverable-return-days
description: "Kestrel keeps undeliverable parcels 5 days at the depot and returns them by default on day 6 with a 3.20 EUR fee."
metadata:
  node_type: memory
  type: reference
---

For an undeliverable parcel Kestrel holds it five days at the local depot, then sends it back on day 6 and bills 3.20 EUR. Customers often reply in the fourth or fifth day, too late for a redirect to be cheap. `ops/undeliverable.py` lists Kestrel parcels with a failed attempt and sends the customer mail on day 1 rather than day 3. Redirects need a phone call to the depot; the number is on the Kestrel partner sheet.

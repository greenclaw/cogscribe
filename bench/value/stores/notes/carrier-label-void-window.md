---
name: carrier-label-void-window
description: "A label can be voided free within 24 h at Brisa, 2 h at Kestrel and not at all at Norvik once the manifest is closed."
metadata:
  node_type: memory
  type: reference
---

Free voiding of unused labels: Brisa 24 hours, Kestrel only 2 hours, Norvik until the day's manifest closes at 16:00. After that the shipment is charged even if nothing was posted. `labels/void.py` knows these windows and refuses early, printing the carrier and the deadline, so packers do not retry an impossible void. In 2026-09 a pile of 80 duplicate Kestrel labels cost 96 EUR because the 2-hour limit had been missed.

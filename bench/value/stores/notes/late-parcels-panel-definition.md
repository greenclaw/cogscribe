---
name: late-parcels-panel-definition
description: "The Late parcels dashboard panel counts carrier events over 48 h without movement and lags real time by about 20 minutes."
metadata:
  node_type: memory
  type: reference
---

The Late parcels panel on the ops dashboard counts parcels whose last carrier event is over 48 hours old and which are not delivered. It reads carrier events, not our own scans, so a parcel stuck inside our warehouse never appears there. Data lags by roughly 20 minutes because `reports/dash_build.py` pulls carrier feeds in a cycle. Kestrel Sunday gaps are excluded by a calendar join; see the Kestrel quirks note.

---
name: dq-postcode-null-alarm
description: "The data quality check alarms when more than 0.8% of incoming parcels lack a postcode; the June 2026 spike to 6% was a column shift."
metadata:
  node_type: memory
  type: project
---

`dq/checks/postcode.py` raises an alarm when over 0.8% of a day's parcels lack a postcode; normal is 0.1 to 0.3%.

**Why:** in 2026-06 a partner inserted a column and every postcode field read the city instead; the null rate hit 6% and 900 labels printed unroutable.

**How to apply:** on alarm, open the partner's raw file and compare header positions before touching our parser.

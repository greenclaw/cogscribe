---
name: customs-broker-weekly-call
description: "The customs broker Rosario Quental calls in on Wednesdays at 11:00 to go through held parcels; bring the report from holds.py."
metadata:
  node_type: memory
  type: reference
---

Our external customs broker, Rosario Quental (rosario@quentalcustoms.example.com), runs a Wednesday 11:00 call about held parcels. Bring the output of `reports/holds.py --open`, sorted by age. Items older than five days get priority, since Norvik returns them at day six. She can fix -D holds the same day if she receives the invoice and a clear product description. Her mobile number is on the partner sheet; use it only for pallets stuck at the port.

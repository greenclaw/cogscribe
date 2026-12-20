---
name: handheld-mdm-enrollment-code
description: "New handhelds are enrolled through the MDM at mdm.example.com with the group code in the ops safe; a unit takes about 15 minutes"
metadata:
  node_type: memory
  type: reference
---

New handhelds are enrolled in the MDM at mdm.example.com. The group enrollment code is kept in the office safe and the password manager, not in the repo. A unit takes about 15 minutes: factory reset, scan the enrollment QR, wait for the app push, then open the app and confirm the health screen shows API 'ok'. Each unit gets a label PH-0xx on the back that matches its MDM name; spare units are PH-040 to PH-047. Decommission by wiping in the MDM first and only then removing the record.

---
name: brisa-duty-desk-escalation
description: "Brisa's duty desk is ops@brisa.example.com and a phone line open 06:00-22:00; escalate parcels stuck over five days there."
metadata:
  node_type: memory
  type: reference
---

For a parcel stuck at Brisa Freight for over five days, open a ticket by mail to ops@brisa.example.com with the tracking number in the subject, then ring the duty desk if there is no reply within four hours. The desk is staffed 06:00 to 22:00; outside those hours nobody reads the inbox. Ticket answers quote their case id (format BR-and six digits); put it in our `carrier_cases` table so the next shift does not open a duplicate.

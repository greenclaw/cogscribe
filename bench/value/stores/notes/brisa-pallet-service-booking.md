---
name: brisa-pallet-service-booking
description: "Pallet shipments over 20 kg go to Brisa's pallet service, booked by 15:00 the day before through the booking portal."
metadata:
  node_type: memory
  type: reference
---

Anything over 20 kg is shipped as a pallet by Brisa. Booking must be done in their web portal by 15:00 the previous working day; there is no API for it. Ops enters the booking from the list `reports/pallet_tomorrow.py` prints at 14:00. A missed booking pushes the pickup a day and costs a late-delivery credit to the customer, 5 EUR in most contracts. The pickup window is fixed at 08:00 to 10:00 on the north gate.

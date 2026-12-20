---
name: returns-carrier-prepaid-labels
description: "Customer return labels are always Norvik Post prepaid; Brisa and Kestrel do not offer a return drop-off network."
metadata:
  node_type: memory
  type: reference
---

Customer return labels are generated through the Norvik Post returns API only, because Brisa and Kestrel have no drop-off points in most of our delivery area. The label PDF is emailed by `returns/mail.py` and expires after 30 days. A customer who asks for a courier pickup of a return is routed to support and billed 6.90 EUR, which support can waive for faulty goods. Tracking for returns shows under a separate Norvik account, number ending 41.

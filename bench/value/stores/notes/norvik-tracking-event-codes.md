---
name: norvik-tracking-event-codes
description: "Norvik event codes: 10 accepted, 40 out for delivery, 52 failed attempt, 90 delivered; only 90 sets delivered_at."
metadata:
  node_type: memory
  type: reference
---

Norvik Post tracking events arrive as numeric codes: 10 accepted, 20 sorted, 40 out for delivery, 52 failed attempt, 60 held at pickup point, 90 delivered. Only code 90 sets `delivered_at`. Code 60 is not delivery: customers have 10 days to collect, and in 2026-05 support counted 60 as delivered and refused 14 returns wrongly. The full list is in `carriers/norvik/events.py`; unknown codes are stored raw and shown as 'event update'.

---
name: sms-gateway-fixed-five-seconds
description: "The SMS gateway client retries at a fixed 5 s interval, four attempts, because the provider's contract demands it."
metadata:
  node_type: memory
  type: reference
---

The SMS gateway client (tools/notify/sms.py) retries failed sends at a fixed 5-second interval, at most four attempts, with no growth and no randomness. The provider's contract forbids bursts and defines exactly this schedule; a faster or randomised retry gets the sender id blocked for 24 hours, which happened once on 2026-02-19. A fifth failure is written to the dead list and a human is told.

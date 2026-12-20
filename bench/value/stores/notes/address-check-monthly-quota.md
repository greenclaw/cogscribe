---
name: address-check-monthly-quota
description: "AddressLens allows 20,000 lookups a month; overage costs 0.012 EUR per call, and results are cached for 90 days."
metadata:
  node_type: memory
  type: reference
---

The address validation vendor AddressLens gives us 20,000 lookups per month. Past that each call costs 0.012 EUR, which went unnoticed in 2026-08 and cost about 130 EUR. `addrcheck/client.py` caches answers 90 days in `addr_cache.sqlite` keyed by the normalised address line, so repeat customers are free. The current count is at `addrcheck quota`; page ops when it passes 85% before the 20th.

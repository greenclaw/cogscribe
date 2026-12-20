---
name: address-vendor-failover
description: "When AddressLens is down, the checker passes addresses through unverified and tags them unverified=1 for the next-day recheck."
metadata:
  node_type: memory
  type: project
---

If AddressLens times out three times in a row, `addrcheck/client.py` switches to pass-through mode.

**Why:** the vendor had a 5-hour outage on 2026-10-14, and blocking labels would have stopped the whole morning wave.

**How to apply:** rows marked `unverified=1` are re-checked by the 02:00 job; any that fail go to the review queue the next morning. Do not remove the mark when checking by hand, use `addrcheck confirm <id>`.

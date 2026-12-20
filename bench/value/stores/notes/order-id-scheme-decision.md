---
name: order-id-scheme-decision
description: Decision on new order id format (restricted 32-char alphabet) after ticket 3312 mix-up
metadata:
  node_type: memory
  type: project
  originSessionId: d5f373fd-61bc-49ca-8fbc-4c5996fc3d93
  modified: 2026-12-20T14:37:26.183Z
---

Order ids move to ORD- plus 4 chars from the 32-char alphabet `23456789ABCDEFGHJKLMNPQRSTUVWXYZ` (uppercase base36 minus 0/O/1/I). New ids continue from the last issued id, encoded positionally (base32, big-endian). Decided 2026-12-20.

- Last old id: `ORD-23I2` (base36 value 97850), so the first new id is `ORD-4ZKV` (value 97851). Capacity ends at `ORD-ZZZZ` (32^4 values, about 950,700 new ids).
- No new id collides with an old id string (old ids are all `23xx`; new ones start after them).
- Old ids stay valid as-is, with no 0/O or 1/I folding on lookup. 138 groups of old lookalike ids remain (e.g. ORD-2310 vs ORD-23I0, the ticket 3312 pair).
- No check character was adopted (I recommended one; the user did not take it up). L, Q, S, Z, B, D and U/V were kept.

**Why:** ticket 3312 (support/ticket_3312.txt) was the third mix-up of this shape since March, from ids misread over the phone or hand-copied off packing slips.

**How to apply:** when writing id generation, validation or lookup code, use this alphabet and start point. Reject 0/O/1/I in new-format input. Treat old ids as a separate legacy range.

---
name: handheld-cache-timer-time-time
description: "Decision: any cache with a lifetime we construct must pass timer=time.time, because time.monotonic stops while handhelds sleep in the dock"
metadata:
  node_type: memory
  type: project
  originSessionId: df006c9f-3fda-46b3-ba98-dc5e34912ca1
  modified: 2026-12-20T14:32:49.698Z
---

On the handhelds, `time.monotonic()` stands still while the unit sleeps in its dock. A cache lifetime measured with it stretches over the whole night. Incident: unit 17 showed yesterday's prices at 07:00 on 2026-09-15 (wall clock about 12 h elapsed, monotonic 325 s, 3600 s TTL). The same fault was confirmed on two more units, and a restart cleared it.

**Decision:** everything with a lifetime that we construct ourselves (`TTLCache`, `TLRUCache`, `ttl_cache`, `cached(cache=TTLCache(...))`) gets `timer=time.time` passed explicitly. Do not rely on the default timer.

**Why:** the default is `time.monotonic` in cachetools. The desktop test suite never shows the problem because desktops do not suspend.

**How to apply:**
- Pass `timer=time.time` whenever we build a lifetime cache in our own code, and flag any that rely on the default.
- Leave cachetools library defaults alone. The default-timer stub tests also stay as they are.
- Optional extra guard, not yet decided: store the price list's effective date and reject stale entries on read, since `time.time` can jump with clock corrections.
- Only the README example in this repo was changed. The app code that builds the price cache lives elsewhere and has not been updated yet.

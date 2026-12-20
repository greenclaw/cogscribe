---
name: ttlcache-negative-ttl-means-forever
description: "Decision (2026-12-20) that a negative ttl in TTLCache means entries never expire; supersedes the spring decision to raise ValueError"
metadata:
  type: project
---

`TTLCache.__init__` treats any `ttl < 0` as `math.inf`: entries never expire, only maxsize evicts. `ttl == 0` is unchanged. Test: `test_ttl_negative_never_expires` in tests/test_ttl.py. `cache.ttl` reports `math.inf`.

**Why:** the settings service (schema 7, incident/settings_contract.md) writes `lifetime=-1` for "keep for good", and clients must accept it. Depot-09 failed at startup on the old ValueError. This overturns the spring decision (depot 5 had `-3600`, a typo for 3600, and every entry expired on insert; hit rate 0 of 90,417 lookups).

**How to apply:** don't reintroduce a negative-ttl ValueError. A mistyped negative lifetime now silently means "forever", which is the accepted tradeoff. `timedelta` negatives are not handled specially (inf doesn't mix with datetime timers).

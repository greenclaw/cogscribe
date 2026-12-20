---
name: hotdropcache-policy-name
description: Decision that the hottest-key eviction policy class must be named exactly HotDropCache (metric label comes from type(obj).__name__)
metadata:
  node_type: memory
  type: project
  originSessionId: 1feae6bf-dc08-4174-af05-983ad345ec7a
  modified: 2026-12-20T14:36:35.297Z
---

The eviction policy that evicts the hottest key is called `HotDropCache` everywhere: no abbreviation, no other spelling (not `MRU`, not `MruCache`). The `policy` label on `evictions_total` is `type(obj).__name__`, and the Grafana boards and depot runbooks select on that string. The fork did not carry the class yet as of 2026-12-20. Whoever introduces it must use exactly that identifier.

**Why:** On Monday's load trial the eviction board stayed empty. The three prototype hosts reported `MRU` (depot-03, depot-11) and `MruCache` (depot-07), which the panel regex `LRUCache|LFUCache|TTLCache|HotDropCache` did not match.

**How to apply:** When writing or reviewing the prototype policy class, name it `HotDropCache`, with no subclass or wrapper between the class and the emitter. Add a test asserting `HotDropCache.__name__ == "HotDropCache"`. Before a load trial, confirm `policy="HotDropCache"` shows up in a host scrape.

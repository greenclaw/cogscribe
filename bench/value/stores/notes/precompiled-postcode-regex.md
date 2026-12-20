---
name: precompiled-postcode-regex
description: "normalize.py compiles the postcode pattern once at module level; the per-row re.match with a string pattern cost 11 percent of feed time."
metadata:
  node_type: memory
  type: reference
---

A cProfile run of the feed on 3 September 2026 showed re.match with the postcode pattern as a string accounted for 11 percent of the run. Python caches compiled patterns, but the cache lookup plus the long alternation was still visible at 52k orders. The pattern is now POSTCODE = re.compile(...) at the top of tools/orderfeed/normalize.py. The same file keeps two other compiled patterns (phone, country code). Not worth doing elsewhere unless a profile points at it.

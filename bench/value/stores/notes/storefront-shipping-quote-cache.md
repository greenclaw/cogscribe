---
name: storefront-shipping-quote-cache
description: "Checkout shipping quotes are cached 15 minutes per (postcode, weight band, service); a tariff reload clears the cache by hand."
metadata:
  node_type: memory
  type: reference
---

The checkout caches shipping quotes for 15 minutes under the key (postcode, weight band, service) in `quotes/cache.sqlite`. After a tariff reload the cache is not invalidated by itself, so customers kept seeing old prices for up to a quarter of an hour in 2026-10. `tools/tariffs/reload.sh` now ends with `quotes clear`; if you load a sheet by hand, run it yourself. The cache stays warm over night, so first morning orders are the ones most often priced from stale entries.

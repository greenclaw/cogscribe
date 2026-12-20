---
name: fixture-small-feed
description: "tests/fixtures/feed_small.xml holds 14 hand-built orders covering every branch of normalize.py; add a case there before adding a new file."
metadata:
  node_type: memory
  type: reference
---

tests/fixtures/feed_small.xml contains 14 orders. They were built by hand to cover: missing postcode, two parcels in one line, a note with an ampersand, an order with zero lines, and a supplier code the mapping table does not know. Test names refer to orders by their position (order 7 is the zero-line one). When you find a new feed bug, append a 15th order to this file and a matching assertion rather than creating a second fixture file, so the whole picture stays readable in one place.

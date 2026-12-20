---
name: returns-weight-tolerance-check
description: "The bench weighs each return against the original dispatch weight; a gap over 15% sends it to the second inspection lane."
metadata:
  node_type: memory
  type: reference
---

At the returns bench the scale compares the returned parcel with the dispatch weight stored for the order. A difference of more than 15% routes it to the second lane for a manual check, since missing items are the most common return fraud. The tolerance covers packaging differences; 15% came from two months of data in 2026-09 where 91% of honest returns fell within 12%. The check is in `returns/bench.py`, and the lane light is wired to the print queue.

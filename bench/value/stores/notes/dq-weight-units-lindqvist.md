---
name: dq-weight-units-lindqvist
description: "Lindqvist Outdoor sends weight in kg for lines tagged BULK and in grams for all others; the mapper converts by tag."
metadata:
  node_type: memory
  type: reference
---

The Lindqvist Outdoor file has one weight column with mixed units: kilograms for lines tagged BULK, grams everywhere else. `feeds/lindqvist/map.py` converts on the tag. Before the fix in 2026-04, 37 bulk parcels were recorded as 12 grams and got a letter-rate label. Their IT contact, Mats Eklund, confirmed it is intentional on their side and will not change. A data quality rule flags any parcel under 20 g with a declared value over 10 EUR.

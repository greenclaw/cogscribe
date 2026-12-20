---
name: data-quality-recipient-name-length
description: "Carrier name fields are capped: Brisa 35, Kestrel 30 and Norvik 40 characters; the label code truncates on a word boundary."
metadata:
  node_type: memory
  type: reference
---

Carrier systems cap the recipient name: Brisa 35 characters, Kestrel 30, Norvik 40. `labels/names.py::fit_name()` shortens on a word boundary and drops middle names before cutting a surname; company names lose legal suffixes (GmbH, Ltd) first. In 2026-07 a Kestrel label showed a name cut mid-word and the driver could not match it to the door. The limits are in `carriers/limits.yaml`; check there before assuming a carrier accepts a longer field.

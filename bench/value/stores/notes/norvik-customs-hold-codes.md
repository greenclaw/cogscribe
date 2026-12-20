---
name: norvik-customs-hold-codes
description: "Norvik customs holds appear as event 71 with a reason suffix: -D documents, -V value, -R restricted; only -D is fixed by a mail."
metadata:
  node_type: memory
  type: reference
---

A Norvik tracking event 71 means customs hold, and the free text ends with a suffix: `-D` missing documents, `-V` value query, `-R` restricted goods. Only -D can be fixed quickly by mailing the invoice PDF to the customs desk (customs@norvik.example.com) quoting the tracking number; -V and -R need the compliance lead. Holds older than 6 days get returned. `reports/holds.py` lists them with the suffix and the age.

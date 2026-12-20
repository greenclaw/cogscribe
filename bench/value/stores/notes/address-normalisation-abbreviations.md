---
name: address-normalisation-abbreviations
description: "addrcheck expands Str., Rd and Av using addrcheck/abbr.tsv; the table has 214 rows and a unit test pins its row count."
metadata:
  node_type: memory
  type: reference
---

`addrcheck/abbr.tsv` lists the street-type abbreviations expanded before lookup (Str., Rd, Av and so on), 214 rows covering four languages. Adding a row without a thought breaks matches: 'St' is both Saint and Street, so it is deliberately absent. `tests/test_abbr.py` asserts the row count so that an accidental duplicate or a lost line shows up in review. Update the number in the test in the same commit as any new row.

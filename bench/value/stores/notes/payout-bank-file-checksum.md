---
name: payout-bank-file-checksum
description: "The payout bank file includes a control sum; the bank rejects the whole file if it differs from the line total by one cent."
metadata:
  node_type: memory
  type: reference
---

The XML bank file written by `payouts/bank_file.py` has a control sum in its group header. The bank refuses the entire file when it does not equal the sum of the transactions, even by one cent, and gives only a generic error. After a rejection in 2026-07 we added `payouts/verify_file.py`, which recomputes the sum from the file itself, and the upload script runs it first. If it fails, regenerate; do not edit the XML by hand.

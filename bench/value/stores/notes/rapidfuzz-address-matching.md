---
name: rapidfuzz-address-matching
description: "Address matching uses rapidfuzz.fuzz.token_set_ratio with cutoff 88; fuzzywuzzy was dropped after a 14x slowdown on the depot import."
metadata:
  node_type: memory
  type: project
---

The depot import matches free-text addresses against the street index with rapidfuzz.fuzz.token_set_ratio and a cutoff of 88. **Why:** fuzzywuzzy needed 41 minutes for the 52k-row March 2026 import and rapidfuzz needs under 3; a cutoff of 85 produced wrong matches between 'Mill Lane' and 'Mill Road', 90 missed abbreviations such as 'St'. **How to apply:** keep the cutoff in tools/depot/matching.py as MATCH_CUTOFF, change it only with a run over tests/fixtures/addresses_labeled.csv, and report precision on that file in the PR.

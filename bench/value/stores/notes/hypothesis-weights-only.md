---
name: hypothesis-weights-only
description: "hypothesis is used only in tests/test_weights.py for the weight parser, with deadline=None; elsewhere example tests are preferred."
metadata:
  node_type: memory
  type: reference
---

hypothesis appears in one file, tests/test_weights.py, which checks that parse_weight('1.250 kg'), '1250 g' and '1,25kg' agree and that formatting then parsing round-trips. It found the 'kg' with no space case in January 2026. The profile sets deadline=None because the first example always pays a 300 ms import cost on CI. Max examples is 200 locally and 50 on pull requests. We did not extend it to other tools: the rest of the inputs are too structured for useful shrinking.

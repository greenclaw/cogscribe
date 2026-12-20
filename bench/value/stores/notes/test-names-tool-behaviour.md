---
name: test-names-tool-behaviour
description: "Test functions are named test_<tool>_<behaviour>, written as a sentence, so a failing name reads as a bug report."
metadata:
  node_type: memory
  type: feedback
---

Name tests `test_<tool>_<behaviour>`, for example `test_roster_skips_depots_without_shifts`.
**Why:** failures reach the on-call engineer as one line in a chat alert, and a sentence-like name saves opening the log.
**How to apply:** one behaviour per test; avoid numbered names such as test_case_3. Parametrised tests put the case id in the pytest ids list so it shows in the alert.

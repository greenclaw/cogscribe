---
name: ci-flaky-test-quarantine-list
description: "CI skips tests listed in ci/quarantine.txt with a warning; entries expire after 14 days or the job fails"
metadata:
  node_type: memory
  type: reference
---

Flaky tests are not deleted but listed in ci/quarantine.txt, one test id per line followed by an ISO date, the day the entry expires (default: 14 days after adding). The CI runner skips quarantined tests and prints a warning count. Once an entry's date passes, the pipeline fails with 'quarantine expired: <id>' until the test is fixed or the date consciously extended with a reason in the commit message. As of 2026-12 there are three entries, two of them on handheld-sim timing.

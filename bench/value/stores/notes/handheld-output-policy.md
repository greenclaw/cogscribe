---
name: handheld-output-policy
description: "Output rules for code running on depot handhelds - never print, log only via logger \"depot.evict\""
metadata:
  node_type: memory
  type: project
  originSessionId: 6cfde4ce-4569-4df8-98f7-b61d75b96e09
  modified: 2026-12-20T15:01:55.984Z
---

On the handhelds, stdout is wired to the label printer (/dev/ttyS1) and stderr to /dev/null. Decision (user, 2026-12-20): our code never prints. Anything the office should see goes through Python `logging` to the logger named exactly `depot.evict`, at any level. The forwarder accepts only that name and drops all others, including module-named loggers (`logging.getLogger(__name__)`).

**Why:** Tuesday 2026-12-15 (depot 14, unit 9) one cause produced both symptoms: "dropped tariff ..." lines went to stdout and printed ~300 nonsense slips, and the office messages never arrived because they were not on `depot.evict`. See incident/slip.txt and incident/handheld.toml.

**How to apply:** In handheld code, use `logging.getLogger("depot.evict")`, not `print` and not `__name__` loggers. Summarize bulk events in one message instead of one per item.

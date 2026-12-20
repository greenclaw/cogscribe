---
name: monitoring-alert-noise-cleanup-2026-09
description: "In 2026-09 the alert rules were cut from 41 to 17 after on-call found 70% of pages needed no action"
metadata:
  node_type: memory
  type: project
---

In September 2026 we reviewed 3 months of pages: 70% needed no action. Alert rules were cut from 41 to 17.
**Why:** engineers started to ack and ignore; one real disk page sat 40 minutes.
**How to apply:** a rule may page only if a person can do something useful within 15 minutes. Everything else goes to chat or a daily digest. When adding a rule in monitoring/rules/, say in the commit message what the responder does when it fires; if you cannot say, it is not a page.

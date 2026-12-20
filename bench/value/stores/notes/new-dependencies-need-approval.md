---
name: new-dependencies-need-approval
description: "Ask before adding any third-party package; the offline depot build boxes mirror only about forty packages."
metadata:
  node_type: memory
  type: feedback
---

Do not add a third-party dependency without asking.
**Why:** the depot build boxes have no internet and carry a mirror of about forty packages; every addition needs Priya to extend the mirror and pass the security checklist, which took nine days last time.
**How to apply:** try the standard library first. If a package is really needed, propose it with the reason, the licence and its transitive dependency count in the PR description before writing code that imports it.

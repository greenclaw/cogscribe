---
name: type-ignore-budget
description: "scripts/count_ignores.sh fails CI when the repo has more than 12 'type: ignore' comments; each one must name the error code."
metadata:
  node_type: memory
  type: reference
---

CI runs scripts/count_ignores.sh, which greps for 'type: ignore' and fails if there are more than 12 or if any lacks a bracketed error code such as [arg-type]. The count was 57 in January 2026 and dropped to 9 after a cleanup week. The cap is deliberately close to the current count so that adding one forces a conversation. If you must raise it, edit the number in the script in a separate commit with the reason in the message.

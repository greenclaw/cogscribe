---
name: codeowners-billingkit
description: "billingkit/ and its tests require approval from Marta Quill; deploy/ requires Tobias Renn; everything else any one engineer."
metadata:
  node_type: memory
  type: reference
---

CODEOWNERS lists only two guarded paths. billingkit/ and tests/billing/ need Marta Quill's approval, because they produce the invoices customers receive. deploy/ and scripts/deploy* need Tobias Renn. Everything else needs one approval from anyone on the team except the author. Branch protection requires the CI job named 'checks' and one approval; admins cannot bypass in 2026 after the March incident. If the owner is on leave, the fallback is Ines Oyelaran, listed after the owners as second approver.

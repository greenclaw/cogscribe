---
name: partner-contract-sla-credits
description: "Brisa credits 100% of postage after 3 days late, Norvik 50% after 2 days; Kestrel offers no automatic credits."
metadata:
  node_type: memory
  type: reference
---

The service level clauses in the 2026 contracts: Brisa refunds the full postage when delivery is more than 3 working days late; Norvik gives 50% after 2 working days; Kestrel pays nothing automatically and only responds to a written claim. `reports/credits_due.py` computes expected credits monthly so finance can match them against invoices. In 2026-10 it found 312 EUR of Brisa credits missing from the invoice; they were reissued after one phone call.

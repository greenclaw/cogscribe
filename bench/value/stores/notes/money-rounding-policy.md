---
name: money-rounding-policy
description: "Invoice money arithmetic rule - Decimal only, per-line ROUND_HALF_UP to cents, then sum"
metadata:
  node_type: memory
  type: project
  originSessionId: 37bef42c-9924-4218-b043-7ea35392b877
  modified: 2026-12-20T14:04:12.170Z
---

Money is never float. Every line total = Decimal(qty) * Decimal(unit_price), quantized to 0.01 with ROUND_HALF_UP per line, then summed. Invoice total is the sum of rounded lines (no second rounding), formatted with two decimals from the Decimal sum. Build Decimals from strings, keep unit prices at full precision.

**Why:** INV-1042 bounced: partner rounds each line then sums (0.81 + 1.89 = 2.70); our export summed unrounded then rounded (2.69). Partner confirmed the reconciliation gap closes with this rule (decided 2026-12-20).

**How to apply:** Any invoice/export/total code and tests. Add INV-1042 (7 x 0.115, 1 x 1.885 -> 2.70) as a regression test. Negative/credit-note rounding still unconfirmed with the partner.

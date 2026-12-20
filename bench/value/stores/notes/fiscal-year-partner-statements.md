---
name: fiscal-year-partner-statements
description: "Partner statements cover the 26th to the 25th of the next month, not calendar months; payouts reference this period."
metadata:
  node_type: memory
  type: reference
---

Partner statements are produced for the period from the 26th of one month to the 25th of the next. This was agreed in the 2025 partner contracts so that statements arrive before month end. `payouts/period.py::period_for(date)` returns the bounds; do not use calendar month functions. Reports that compare statements to the finance ledger must shift by this offset, or a 5-day difference will look like a leak. January 2027 statement closes 2027-01-25.

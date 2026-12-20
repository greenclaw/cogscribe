---
name: brisa-fuel-surcharge-monthly
description: "Brisa publishes its fuel surcharge on the 1st of each month; it lives in tariffs/surcharge.csv and stood at 8.5% in October 2026."
metadata:
  node_type: memory
  type: reference
---

Brisa Freight changes its fuel surcharge monthly and emails the percentage on the 1st. Add a row to `tariffs/surcharge.csv` (carrier, month, pct) the same day; the quote tool reads the row for the shipment month. October 2026 was 8.5%, November 8.0%, December 8.9%. A missing row makes the quote fall back to last month's value and print a warning in the log; check the log, since the fallback has once stayed in place for 11 days.

---
name: billing-line-index-speedup
description: "Adding an index on invoice_lines(invoice_id) cut the month-end statement run from 41 s to 0.6 s on the 180k-line database."
metadata:
  node_type: memory
  type: project
---

The statement command took 41 s in June 2026 for 180k lines. EXPLAIN QUERY PLAN showed a full table scan of invoice_lines for every invoice. **Why it matters:** the schema file had the foreign key but never the index, since sqlite does not create one automatically. **How to apply:** after adding a table with a foreign key, add CREATE INDEX in billingkit/schema.sql in the same PR, and check the plan with EXPLAIN QUERY PLAN. The index adds 4 MB to the file and made inserts 6 percent slower, which is fine for batch loads.

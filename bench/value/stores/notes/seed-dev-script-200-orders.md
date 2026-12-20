---
name: seed-dev-script-200-orders
description: "scripts/seed_dev.py creates 200 orders, 6 suppliers and 14 days of history with a fixed random seed, so every laptop has the same data."
metadata:
  node_type: memory
  type: reference
---

Run python scripts/seed_dev.py after make dev-reset. It inserts 6 suppliers, 200 orders across 14 days ending today, 3 partner accounts pointing at the fake partner server, and 9 invoices. A fixed random.Random(2026) seed makes the content identical on every laptop, so screenshots and bug reports match. The script refuses to run when PH_ENV is not dev, and refuses when DATABASE_URL host is not loopback; both checks exist because someone almost seeded the staging database in February 2026.

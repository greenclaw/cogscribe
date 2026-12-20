---
name: pg-dump-window-0130
description: "Nightly pg_dump of the orders database starts 01:30 on ph-db01; moved from 02:00 on 2026-02-09 after a clash"
metadata:
  node_type: memory
  type: project
---

The nightly pg_dump of the orders database starts at 01:30 and takes about 22 minutes. It was at 02:00 until 2026-02-09, when it collided with the nightly feed pull and both slowed to a crawl.
**Why:** the dump takes a long ACCESS SHARE lock set and the feed pull writes in bulk; together they pushed load on ph-db01 above 9.
**How to apply:** keep anything heavy out of 01:20-02:00. Dumps land in /srv/dumps on ph-bk01 and 14 days are kept.

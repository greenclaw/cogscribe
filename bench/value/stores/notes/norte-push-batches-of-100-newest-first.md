---
name: norte-push-batches-of-100-newest-first
description: "The Norte partner's push sends batches of 100, newest first, because their portal shows the latest items on its first page."
metadata:
  node_type: memory
  type: reference
---

Pushes to the partner Norte go out in batches of 100, newest record first, since Norte's portal lists the most recent items on its first page and their staff only look there. Their API accepts up to 200 per call, but Elena agreed 100 with them after a timeout in 2026-03. The Norte schedule is every 30 minutes between 06:00 and 21:00. Other partners have their own rules; read the partner's page in the wiki.

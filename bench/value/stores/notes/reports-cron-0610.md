---
name: reports-cron-0610
description: "Report cron jobs start at 06:10, ten minutes after the 06:00 backup, since reports on the 512 MB host were OOM-killed while the backup ran."
metadata:
  node_type: memory
  type: project
---

Report jobs are scheduled at 06:10 in deploy/crontab.example. **Why:** the nightly backup uses about 300 MB on the shared 512 MB report host and is usually finished by 06:05; in April 2026 a report starting at 06:00 was killed by the out-of-memory killer three nights running. **How to apply:** new memory-hungry jobs should start after 06:10 or before 05:30. The backup's finish time is logged as 'done backup N s' in its log, so check the last week's numbers before choosing a slot. Moving the backup is not an option because the depot tape pick-up happens at 07:00.

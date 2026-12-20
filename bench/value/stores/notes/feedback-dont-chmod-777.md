---
name: feedback-dont-chmod-777
description: "When a job fails with permission denied, fix ownership or group; do not chmod 777; shared dirs use group deploy with setgid"
metadata:
  node_type: memory
  type: feedback
---

When a job fails with 'permission denied', fix owner or group; never chmod 777.
**Why:** the 2026-07 audit found /var/lib/parcelhub/tmp world-writable, left from a quick fix; other users could replace files that jobs later read.
**How to apply:** shared directories use group deploy with setgid: `chgrp deploy <dir> && chmod 2775 <dir>`, and cron jobs run under a user in that group. Check the umask of the failing job (cron uses 022 unless set) before blaming the directory.

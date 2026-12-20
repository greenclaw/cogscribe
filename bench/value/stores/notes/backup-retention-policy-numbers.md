---
name: backup-retention-policy-numbers
description: "Dumps: daily 14, weekly 8, monthly 12; config tars 30; offsite last 4; the monthly of December is kept for 7 years"
metadata:
  node_type: memory
  type: reference
---

Retention on ph-bk01: daily dumps 14, weekly (Sundays) 8, monthly (first of month) 12. Config tars are 30 days. The offsite copy holds only the four newest. One exception: the December monthly dump is moved to /srv/dumps/keep and retained seven years, because accounting needs the year-end ledger state. The 2025 one is in there; the 2026 one is created on 2027-01-01. The pruning script is /opt/parcelhub/bin/prune-dumps and takes --dry-run, which you should run before changing any number.

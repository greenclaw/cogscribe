---
name: apt-unattended-upgrades-policy
description: "Security updates install automatically at 05:00 UTC on app and backup hosts; ph-db01 is manual, monthly, first Tuesday"
metadata:
  node_type: memory
  type: reference
---

ph-app01 and ph-bk01 install security updates automatically (unattended-upgrades, 05:00 UTC), with automatic reboot disabled. ph-db01 is patched by hand on the first Tuesday of the month, after the dump check, because the 2026-05 chrony incident came from an unattended change. Package holds: postgresql-16 and pgbouncer are pinned, so a major jump never happens by itself. Kernel updates wait for a reboot, scheduled with a maintenance announcement; `needrestart -r l` lists what still runs old code after an upgrade.

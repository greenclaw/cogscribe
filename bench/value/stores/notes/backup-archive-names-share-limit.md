---
name: backup-archive-names-share-limit
description: "Backup archives are named <depot>-<YYYYMMDD>.tar.zst; the remote share rejects paths over 180 characters."
metadata:
  node_type: memory
  type: reference
---

Nightly backups are written as <depot>-<YYYYMMDD>.tar.zst, for example LIS-20260415.tar.zst, to the share at /mnt/backup/ph. The remote share rejects any full path longer than 180 characters, and the failure is silent on the sender side, so the restore test checks the file arrives with the right size. Keep the sub-directory names short. Retention is 35 days for dailies and 12 months for the first-of-month archive.

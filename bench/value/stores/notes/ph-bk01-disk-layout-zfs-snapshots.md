---
name: ph-bk01-disk-layout-zfs-snapshots
description: "ph-bk01 uses ZFS pool 'tank' with hourly snapshots kept 48 h; deleting a dump file does not free space until snapshots expire"
metadata:
  node_type: memory
  type: reference
---

ph-bk01 stores everything on a ZFS pool named tank, with an hourly snapshot job that keeps 48 snapshots. Consequence: when the volume is nearly full and you delete an old dump, `df` does not change until the snapshots holding it expire, up to two days later. Free space urgently with `zfs destroy tank/srv@<snapshot>` for the oldest snapshots, after checking `zfs list -t snapshot`. Never destroy the dataset itself. Scrubs run on the first Sunday of the month and take about 5 hours.

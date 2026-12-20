---
name: ph-ci01-ssd-wear-check
description: "ph-ci01's SSD was at 71% wear in 2026-11; replacement is planned for 2027-02 and smartctl is checked monthly"
metadata:
  node_type: memory
  type: reference
---

The SSD in ph-ci01 reported 71% of its rated wear in 2026-11 via `smartctl -a /dev/nvme0`, field 'Percentage Used'. Image builds and the pip cache are write-heavy. Replacement is planned for 2027-02 as a planned weekend swap with the runner config restored from ops/ci/; budget was approved in the 2026-11 planning. Until then, a monthly check is on the first Monday's on-call checklist, and a reading above 85% moves the swap forward. The registry itself is not on this disk.

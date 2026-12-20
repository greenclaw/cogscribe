---
name: label-printer-queue-names
description: "CUPS queues are lbl-dock1 to lbl-dock4 and lbl-returns; the last one takes 100x150 mm stock while the rest take 4x6 inch."
metadata:
  node_type: memory
  type: reference
---

Label printing goes through CUPS queues named `lbl-dock1` to `lbl-dock4` and `lbl-returns`. The returns printer uses 100x150 mm stock, the dock queues take 4x6 inch, and the 2 mm difference once shifted all Norvik return barcodes into the margin. Queue state shows in `lpstat -p`; a queue that says 'paused' after a paper-out must be re-enabled with `cupsenable`, otherwise the packing app waits silently for up to 15 minutes.

---
name: data-quality-daily-digest
description: "The dq digest goes at 07:30 to dq@parcelhub.example.com; a clean run is silent apart from a one-line summary."
metadata:
  node_type: memory
  type: reference
---

`dq/digest.py` mails a summary at 07:30 every day to dq@parcelhub.example.com. It lists failed checks with sample rows (at most 5 each). A day with no failures still sends one line, 'dq: 41 checks ok', so silence means the job itself died. Mail goes through the internal relay at 192.0.2.25; if it is down the digest is written to `dq/out/` instead and nobody is told, so look there when mails stop.

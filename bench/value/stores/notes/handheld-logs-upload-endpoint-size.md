---
name: handheld-logs-upload-endpoint-size
description: "Handhelds upload diagnostic logs to /v1/diag on request; nginx allows 2 MB bodies there and 64 KB elsewhere"
metadata:
  node_type: memory
  type: reference
---

Diagnostic log upload from a handheld goes to POST /v1/diag. In /etc/nginx/conf.d/handheld.conf that location has client_max_body_size 2m, every other location 64k. A handheld whose log exceeds 2 MB gets a 413 and shows 'upload failed' on screen; the fix is the on-device 'trim log' menu, not a bigger limit. Uploaded files land in /var/lib/parcelhub/diag/<unit>/ and are removed after 21 days. Disk use there peaked at 3 GB in 2026-09, after a firmware bug made units upload hourly.

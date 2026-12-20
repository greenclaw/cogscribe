---
name: spool-retention-days-zero
description: "In spool.ini, retention_days = 0 means delete a spool file right after it prints; the cleaner is never disabled by a number."
metadata:
  node_type: memory
  type: reference
---

In /etc/ph/spool.ini the setting retention_days = 0 makes the spool cleaner delete each label file right after a successful print; a positive number keeps files that many days. There is no value that disables the cleaner, and negative numbers are rejected at start-up with an error. The default is 3 days. Tobias sets 0 only on Setúbal, which has little disk.

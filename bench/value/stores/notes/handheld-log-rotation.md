---
name: handheld-log-rotation
description: "Handheld logs use RotatingFileHandler: 512 KB, 3 backups, in the app files dir; support asks for the zip from Settings > Export logs."
metadata:
  node_type: memory
  type: reference
---

handheld/logging_setup.py attaches a RotatingFileHandler with maxBytes=512 KB and backupCount=3, so at most 2 MB of text is kept in files/logs/. The Settings screen has Export logs, which zips them and shares through the Android share sheet. Lines are plain text with the device id as the first field, not JSON, since support staff read them on the phone. The log never contains customer names; scans are recorded as a parcel code plus symbology. Keep new log lines under 200 characters.

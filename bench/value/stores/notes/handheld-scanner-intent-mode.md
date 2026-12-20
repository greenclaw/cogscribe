---
name: handheld-scanner-intent-mode
description: "The handheld scanner SDK (ScanKit 3.2) is set to broadcast intents, not keystroke wedge; the app listens for com.example.scankit.SCAN."
metadata:
  node_type: memory
  type: reference
---

ScanKit 3.2 on the handhelds can type scans like a keyboard or broadcast an Android intent. The app uses the intent mode: the receiver for com.example.scankit.SCAN reads the extra 'data' and 'symbology'. Keystroke mode was abandoned in 2026 because a scan during a dialog landed in the wrong text field and a driver confirmed a delivery with a partial code. The profile is pushed by the device manager; if scans stop arriving, check that the profile name is 'parcelhub' in the ScanKit settings screen.

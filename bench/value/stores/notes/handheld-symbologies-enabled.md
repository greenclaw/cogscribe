---
name: handheld-symbologies-enabled
description: "The scanner profile enables Code 128 and EAN-13 only; Code 39 was turned off after misreads of damaged Code 128 labels in July 2026."
metadata:
  node_type: memory
  type: reference
---

The ScanKit profile enables Code 128 and EAN-13 only. In July 2026 about 1 in 400 scans of scuffed Code 128 parcel labels returned a valid-looking Code 39 string with a different content, which the app accepted. Disabling Code 39 removed the problem; no supplier uses it. If a new carrier brings other label types, add the symbology to the profile in deploy/handheld/scankit_profile.json and add a sample image to tests/fixtures/labels/. The app also rejects any code shorter than 8 characters.

---
name: brisa-manifest-rejection-reasons
description: "Brisa rejects a manifest for a postcode of the wrong length, a missing phone for express, or a parcel over 30 kg; the reason is in the .rej file."
metadata:
  node_type: memory
  type: reference
---

When Brisa rejects a manifest, a `.rej` file appears next to the upload with one reason per line. The three usual ones: postcode not 5 digits (with a stray space), express service without a recipient phone, and weight over 30 kg on the standard service. `partners/brisa/manifest.py` pre-checks these three, which cut rejections from about 40 a month to 3 after 2026-06. Fix the rows and resubmit only those rows; a full resubmission creates duplicates.

---
name: handheld-profile-json-order
description: "The generated handheld profile.json keeps `version` as its first key and carries a generated_at stamp, so it is not reproducible."
metadata:
  node_type: memory
  type: reference
---

The profile.json that handheld/provision.py builds for each device keeps `version` as the very first key, because the vendor's tiny parser reads only the first 64 bytes to decide whether to accept the file. After that the keys follow the order of the template. The file also holds a `generated_at` timestamp, so two builds are never identical; diff them with `jq -S` and ignore that line.

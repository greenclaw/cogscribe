---
name: vendored-wheels-handheld
description: "The handheld build installs from vendor/wheels (31 wheels, 14 MB) because depot Wi-Fi blocks pypi; refresh with scripts/vendor_wheels.sh."
metadata:
  node_type: memory
  type: reference
---

handheld/ builds on a machine inside the depot network where outbound access to package indexes is blocked. vendor/wheels/ holds 31 prebuilt wheels (14 MB) for the arm64 Android target, and the build runs pip install --no-index --find-links vendor/wheels. scripts/vendor_wheels.sh rebuilds the folder from requirements/handheld.txt on a networked laptop. Commit the wheels with git lfs: the pointer files are about 130 bytes each and the clone stays small.

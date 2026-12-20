---
name: pip-licenses-ci-check
description: "CI runs pip-licenses and fails on GPL or AGPL packages; an allowlist in scripts/license_allow.txt covers two LGPL libraries."
metadata:
  node_type: memory
  type: reference
---

The checks job runs pip-licenses --format=json over the locked environment and compares against policy: allowed MIT, BSD, Apache-2.0, PSF, MPL-2.0; denied GPL and AGPL. scripts/license_allow.txt names two LGPL packages (chardet and one font helper) that are used dynamically and were approved by Marta Quill in January 2026. If a new dependency fails the check, do not add it to the allowlist in the same PR; open a discussion with the reasoning and wait for approval.

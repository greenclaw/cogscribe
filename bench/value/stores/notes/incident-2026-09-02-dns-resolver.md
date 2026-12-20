---
name: incident-2026-09-02-dns-resolver
description: "On 2026-09-02 the office resolver went down and CI could not pull packages for 50 minutes; /etc/resolv.conf now has two upstreams"
metadata:
  node_type: memory
  type: project
---

On 2026-09-02 pip installs in CI timed out for 50 minutes. Cause: ph-ci01 used one resolver, the office router, which hung after a firmware update.
**Why:** only one nameserver line in resolv.conf; the failure looked like a package index outage.
**How to apply:** ph-ci01 now lists 192.0.2.53 (internal cache) first and a public resolver second. When a CI job fails with 'Temporary failure in name resolution' or 'Read timed out', run `dig example.com` on ph-ci01 before blaming the package index.

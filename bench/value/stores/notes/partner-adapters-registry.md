---
name: partner-adapters-registry
description: "Partner push adapters sit in tools/partners/adapters, one file each, registered with @adapter('name') and listed by ph-partners --list."
metadata:
  node_type: memory
  type: reference
---

A partner integration is one file in tools/partners/adapters/ defining a class with build_payload() and send(). The decorator @adapter('name') registers it at import time, and __init__.py imports every module in the folder with pkgutil, so no central list needs editing. ph-partners --list prints registered names, which is the quickest way to see whether your new file was picked up. Adapters must not read environment variables directly; they receive a plain settings object from the CLI layer.

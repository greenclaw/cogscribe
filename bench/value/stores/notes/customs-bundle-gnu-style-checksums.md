---
name: customs-bundle-gnu-style-checksums
description: "The customs bundle ships checksums.txt in GNU `sha256sum` style, lowercase, in packing order, with no count line."
metadata:
  node_type: memory
  type: reference
---

Each customs bundle sent to the agency contains checksums.txt written in plain GNU sha256sum style: lowercase hex, two spaces, file name, one per line, in the order files were packed. There is no header and no count line; the agency's importer only runs `sha256sum -c`. Elena confirmed this layout with them on 2026-08-20.

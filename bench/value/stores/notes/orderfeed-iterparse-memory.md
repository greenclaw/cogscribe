---
name: orderfeed-iterparse-memory
description: "The 40 MB supplier feed is parsed with ElementTree.iterparse and clear(); peak memory fell from 900 MB to about 60 MB."
metadata:
  node_type: memory
  type: project
---

Parsing the full supplier XML with ET.parse used about 900 MB on the feed host and was OOM-killed twice in busy weeks of 2026. **Why it works:** iterparse yields each <order> end event and we call elem.clear() immediately, so only one order is alive at a time; peak memory is about 60 MB for a 40 MB file and runtime rose from 3.1 s to 3.6 s. **How to apply:** keep parsing streaming in tools/orderfeed/fetch.py; do not collect all elements into a list before normalizing.

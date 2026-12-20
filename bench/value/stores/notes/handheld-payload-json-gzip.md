---
name: handheld-payload-json-gzip
description: "Handheld sync sends gzip-compressed JSON (level 5); msgpack was tested and saved only 8 percent more, not worth a second format."
metadata:
  node_type: memory
  type: project
---

The handheld uploads scan events as JSON compressed with gzip level 5. A typical shift of 600 scans is 210 kB as JSON and 19 kB compressed. **Why not msgpack:** the spike in June 2026 gave 17 kB, only 8 percent smaller after compression, while adding a dependency and making payloads unreadable in support tickets. **How to apply:** keep payloads as JSON; if upload size matters on weak signal, reduce field names in handheld/events.py rather than switching formats.

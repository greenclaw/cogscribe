---
name: poller-cursor-dat-removed
description: "The old carrier poller, removed 2026-06-02, kept its position in cursor.dat written in place; any leftover file can be deleted."
metadata:
  node_type: memory
  type: reference
---

The carrier poller that ran until 2026-06-02 kept its position in a file called cursor.dat, rewritten in place at every poll. After a crash it sometimes re-read a day of events, which is why duplicates appear in the April and May archives. The poller was replaced by the carrier's push feed, and cursor.dat files on hosts Lisbon-2 and Porto-1 are leftovers that can be removed.

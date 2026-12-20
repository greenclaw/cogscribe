---
name: archive-scandir-listing
description: "Listing the 300k-file archive directory with os.scandir takes 1.2 s; glob.glob took 9 s because it stat()s each entry."
metadata:
  node_type: memory
  type: reference
---

The nightly archive job lists about 300k small files. glob.glob('*.json.gz') took 9 s on the NAS mount; os.scandir with a startswith check on entry.name took 1.2 s because DirEntry avoids a stat per file for names, and entry.stat() is only called for files that survive the name filter. The job is scripts/prune_archive.py. If you need the age of every file, use the stat result cached on the DirEntry, which on Linux costs one call each.

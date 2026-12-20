---
name: entry-size-counting
description: Decided rule for counting how much room an address-list entry takes (UTF-8 bytes + 64 flat); applies to all limits in settings
metadata:
  node_type: memory
  type: project
  originSessionId: 9df1a767-5d73-4d24-83a4-b9eff63f01fe
  modified: 2026-12-20T15:02:19.763Z
---

Wherever we count how much room an entry takes, the cost is the length of its text in UTF-8 bytes plus a flat 64 bytes of bookkeeping. Never characters, never the bare text alone. All limits in our settings are meant in this unit.

**Why:** Unit 5 was killed at 11,000,000 bytes while its address list counted only 1,310,000 characters against a 2,000,000 limit. 131,000 entries x 64 bytes overhead = 8.4 MB, plus about 2.18 bytes per character of text. The bench probe (handheld image, compact store) gave 64 + 1/2/3 bytes per char for ASCII/umlaut/Japanese. See incident/unit_5.txt and incident/probe.txt.

**How to apply:** Any code, config or review touching entry-size limits should use `64 + len(text.encode("utf-8"))` per entry and treat settings limits as bytes in that sense. Flag anything that counts characters.

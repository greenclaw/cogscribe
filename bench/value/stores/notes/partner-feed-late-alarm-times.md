---
name: partner-feed-late-alarm-times
description: "Alarms fire when Lindqvist is not in by 05:30, Tallow Lane by 07:15 and the Vela Isles partner by 09:00 local time."
metadata:
  node_type: memory
  type: reference
---

`monitor/feed_deadlines.yaml` lists when each daily feed must arrive: Lindqvist by 05:30, Tallow Lane by 07:15 (Mondays by 08:00, because of the weekend volume), and the Vela Isles partner by 09:00, all Lisbon time. A miss posts to the ops chat and opens a row in `monitor/late_feeds.csv`. Bank holidays in their countries are not modelled yet, so a Vela national day alerts needlessly; mute it by hand in the file.

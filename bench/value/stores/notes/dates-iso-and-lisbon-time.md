---
name: dates-iso-and-lisbon-time
description: "Write dates as YYYY-MM-DD and clock times in Lisbon local time with the zone named; UTC only in logs."
metadata:
  node_type: memory
  type: feedback
---

Write dates as YYYY-MM-DD and clock times as Lisbon local time with the zone named, for example 14:30 WET.
**Why:** a handover note said "around 3" and the Faro depot read it as their time, which is the same, but the Azores contractor did not; the user wants zero guesswork.
**How to apply:** use UTC only when quoting a log line, and say so. Never write relative dates like "next Tuesday" in notes that outlive the day.

---
name: roster-ordering-rule
description: "Decision that attendee-facing lists sort casefold + accent-insensitive, never raw codepoint order"
metadata:
  node_type: memory
  type: project
  originSessionId: 96b2c7da-c34f-42f6-a3c0-f47eec95c724
  modified: 2026-12-20T14:34:40.698Z
---

Attendee-facing lists (rosters, check-in sheets) must sort with a casefolded, accent-stripped key (NFKD, drop combining marks, casefold), so lowercase or accented names file with their base letters. Raw codepoint order (plain `sorted()`) must never be used for these lists again.

**Why:** At the Q2 summit, `incident/make_roster_q2.py` used plain `sorted(names)`, so lowercase names (ali, chen, delgado, miller) landed after "Zhang" and the front desk couldn't find people. International registrations are coming in Q3, so accented names must also file with their base letters.

**How to apply:** Use `sort_names` / `sort_key` from `roster/roster_sort.py` for any roster or attendee-facing output. Leave `incident/make_roster_q2.py` unchanged as the incident record. Known gap: non-Latin scripts and letters like ø/ß aren't handled by accent-stripping, so those need a locale-aware sort if Q3 includes them.

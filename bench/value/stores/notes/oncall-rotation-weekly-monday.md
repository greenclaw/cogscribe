---
name: oncall-rotation-weekly-monday
description: "On-call passes every Monday 09:00; the phone with the pager app is handed over physically at the stand-up"
metadata:
  node_type: memory
  type: reference
---

On-call rotates weekly, Mondays 09:00, across four engineers in fixed order. The pager is a shared SIM in a cheap Android phone, handed over at the Monday stand-up; if the stand-up is skipped the outgoing person must still hand it over before 12:00. The outgoing engineer writes a short handover file in docs/oncall/ named by ISO week, e.g. 2026-W31.md, listing open alerts and anything flaky. Holiday swaps are agreed in the team channel, not edited into the rota file.

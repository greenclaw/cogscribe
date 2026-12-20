---
name: adr-folder-numbering
description: "Architecture decisions live in docs/adr/ as NNNN-title.md; the last one is 0017; each has Status, Context, Decision."
metadata:
  node_type: memory
  type: reference
---

Architecture decision records live in docs/adr/, named NNNN-short-title.md with a four-digit number. The last one is 0017 (decide-depot-hostnames). Each file has three headings only: Status, Context, Decision. Superseded ADRs stay and get the line "Superseded by 00NN" under Status. Write an ADR when a choice would be expensive to reverse or someone asks "why did we do it like this" a second time.

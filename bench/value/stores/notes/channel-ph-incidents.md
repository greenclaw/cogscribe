---
name: channel-ph-incidents
description: "Incidents go to #ph-incidents; the on-call engineer is paged through the pager rota at pager.example.com."
metadata:
  node_type: memory
  type: reference
---

Production problems are reported in #ph-incidents, one thread per incident, first message stating the symptom and start time in UTC. Paging is done at https://pager.example.com/rota; the on-call engineer acknowledges within 15 minutes. Customer-facing wording is never posted in the channel; it goes to the support lead, Nadia, who owns outbound messages.

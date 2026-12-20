---
name: ci-pipeline-timing-budget
description: "Full CI pipeline takes about 7 minutes; the team rule is to investigate when it passes 10"
metadata:
  node_type: memory
  type: reference
---

A full pipeline on ph-ci01 takes roughly 7 minutes: lint about 1, unit tests about 3, handheld simulator about 2, image build about 1. The informal rule since 2026-04 is that anything over 10 minutes gets looked at before merge, usually a test that began hitting the network or a cold pip cache. The pip cache sits at /var/cache/ci/pip and is shared by labels; wiping it makes the next run about 4 minutes slower, once. Stage timings are in the CI job summary, bottom of the page.

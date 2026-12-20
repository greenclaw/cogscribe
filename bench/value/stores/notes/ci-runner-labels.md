---
name: ci-runner-labels
description: "The three CI runner labels on ph-ci01 and which jobs are allowed to use each"
metadata:
  node_type: memory
  type: reference
---

ph-ci01 registers three runner labels. 'light' has 2 CPUs and runs lint and unit jobs, up to 4 at once. 'docker' is the privileged one that builds images; keep it for build jobs only. 'handheld-sim' runs the simulator tests for the cachetools fork and is serial, one job at a time, because it binds fixed local port 5599. Jobs with no label run on 'light'. If a job sits queued over 10 minutes, look at handheld-sim first; it is the usual bottleneck.

---
name: ci-runner-labels-depot-lan
description: "CI jobs that must reach staging use the runner label depot-lan; everything else runs on std, which has no network to staging."
metadata:
  node_type: memory
  type: reference
---

There are two CI runner labels. `std` is the default: no route to staging or depot hosts, cheap, parallel. `depot-lan` sits inside the depot VPN and can reach staging; only integration and smoke jobs use it, and there is one machine, so jobs queue. Put `runs-on: depot-lan` only on jobs that need it, and keep them under ten minutes. Jun resets the runner on the first of the month.

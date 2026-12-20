---
name: incident-2026-02-03-power-cut-west-depot
description: "A 4-hour power cut at the west depot on 2026-02-03 left the VPN router down; a UPS with 40 minutes was bought afterwards"
metadata:
  node_type: memory
  type: project
---

On 2026-02-03 a four-hour power cut at the west depot took down its router, so the handhelds there could not reach the API and staff wrote labels by hand.
**Why:** only the printers had a battery; the router and switch did not.
**How to apply:** a small UPS (about 40 minutes of runtime) now feeds the router and switch at every depot. When a depot goes dark in monitoring, ask first 'is there power' by phoning the depot before debugging the VPN. The wg-depots tunnel for west shows 'last handshake' in `wg show`.

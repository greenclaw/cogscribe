---
name: firewall-ports-open-list
description: "Only 22 (from office), 8443 (public) and 9100 (monitoring host only) are open on ph-app01; the rest is closed in nftables"
metadata:
  node_type: memory
  type: reference
---

The nftables rules in /etc/nftables.conf on ph-app01 allow inbound: tcp 22 from the office range, tcp 8443 from anywhere (handheld API), and tcp 9100 only from the monitoring host. PgBouncer's 6432 listens on localhost only. The mail relay's 2525 is bound to the Docker bridge. Rules are kept in ops/nftables/ph-app01.conf in the repo; apply with `nft -f` after a syntax check using `nft -c -f`. A mistake locks you out of ssh, so keep a second session open while loading.

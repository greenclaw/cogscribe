---
name: vpn-office-wireguard-peers
description: "The office-to-hosts VPN is WireGuard on ph-app01 UDP 51820; peers are listed in /etc/wireguard/wg0.conf with a comment naming the owner"
metadata:
  node_type: memory
  type: reference
---

Access to Grafana and the internal hosts goes through WireGuard on ph-app01, UDP port 51820, network 192.0.2.128/26. Each peer block in /etc/wireguard/wg0.conf carries a comment with the owner and the laptop name. A leaver's peer is removed the same day with `wg set wg0 peer <key> remove` and the line deleted from the file, otherwise it returns at the next restart. Adding a peer needs a /32 from the free list at the file's end. Depot tunnels use separate interfaces, wg-depots, with their own file.

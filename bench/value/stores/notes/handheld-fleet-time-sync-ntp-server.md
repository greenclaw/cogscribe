---
name: handheld-fleet-time-sync-ntp-server
description: "Depot routers hand out ph-app01 (192.0.2.11) as NTP server; handhelds sync at boot and every 12 hours"
metadata:
  node_type: memory
  type: reference
---

ph-app01 runs chrony in server mode, allowing the depot subnets, and the depot routers advertise 192.0.2.11 as the NTP server by DHCP. Handhelds sync at boot and every 12 hours. When a depot reports wrong scan timestamps, check the router DHCP option before looking at the handhelds: in 2026-11 the north depot router was reset to factory settings and the handhelds fell back to the manufacturer's default pool, which the firewall blocks. `chronyc clients` on ph-app01 lists who asked recently.

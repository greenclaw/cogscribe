---
name: label-printing-cups-server-depots
description: "Depot label printers are reached through CUPS on ph-app01 at port 631 over the depot VPN; queues are named depot-<code>-zebra"
metadata:
  node_type: memory
  type: reference
---

Depot thermal label printers are driven through CUPS on ph-app01, port 631, reachable only through the depot VPN tunnels. Queues are named depot-<code>-zebra, for example depot-north-zebra. A stuck queue is nearly always a printer that went to sleep or changed its DHCP address: `lpstat -p depot-north-zebra`, then `cancel -a depot-north-zebra`, then check the printer's IP on its status page (printers should hold reservations in the depot router; the east one lost its in 2026-09). Raw mode is used, never driver filters.

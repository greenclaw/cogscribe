---
name: sysctl-somaxconn-nginx-backlog
description: "ph-app01 has net.core.somaxconn=1024 in /etc/sysctl.d/90-parcelhub.conf to match nginx listen backlog; default 4096 on newer kernels"
metadata:
  node_type: memory
  type: reference
---

In 2026-09 nstat on ph-app01 showed listen-queue overflows each morning around 06:00 when depots start. /etc/sysctl.d/90-parcelhub.conf now sets net.core.somaxconn = 1024, and nginx's `listen 8443 ssl backlog=1024` matches it; nginx caps its backlog at the sysctl value, so changing only one does nothing. Verify with `ss -ltn sport = :8443` and look at Send-Q: it should read 1024. The overflow counter (ListenOverflows) has stayed flat since. File is also in the repo under ops/sysctl/.

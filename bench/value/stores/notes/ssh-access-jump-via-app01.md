---
name: ssh-access-jump-via-app01
description: "Reach ph-db01 and ph-bk01 only through ph-app01 as jump host; direct ssh from the office is blocked at the firewall"
metadata:
  node_type: memory
  type: reference
---

ph-db01 and ph-bk01 accept ssh only from ph-app01. Use ProxyJump: `ssh -J deploy@192.0.2.11 deploy@192.0.2.12`. The shared service account is 'deploy', personal accounts exist only on ph-app01. By team convention the key is ~/.ssh/parcelhub_ed25519 and has a passphrase. Adding a person means a line in /etc/ssh/authorized_keys.d/ on ph-app01 only; do not copy keys to the db host, a Friday cleanup in 2026-07 removed three that nobody could explain.

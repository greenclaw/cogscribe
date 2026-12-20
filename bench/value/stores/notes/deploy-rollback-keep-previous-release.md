---
name: deploy-rollback-keep-previous-release
description: "ph-app01 keeps the last 5 release directories under /opt/parcelhub/releases; 'current' is a symlink and rollback is relinking"
metadata:
  node_type: memory
  type: reference
---

Releases are unpacked into /opt/parcelhub/releases/<date>-<short-sha>, and /opt/parcelhub/current is a symlink to the live one. The last five directories are kept; older ones are removed at the end of each deploy. A rollback is: `ln -sfn releases/<older> /opt/parcelhub/current`, then `systemctl reload parcelhub-api` and nothing else. The virtualenv is separate and shared, so a rollback across a dependency change needs `pip install -r` from that release's lock file as well. Database migrations are never reversed automatically.

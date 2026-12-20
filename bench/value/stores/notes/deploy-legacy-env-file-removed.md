---
name: deploy-legacy-env-file-removed
description: "Until it was removed on 2026-02-16, deploy-legacy.sh took its environment name only from the file /etc/ph-env on the host."
metadata:
  node_type: memory
  type: reference
---

The former deploy-legacy.sh, deleted on 2026-02-16, took the environment name (staging or production) only from the one-word file /etc/ph-env on each host, and ignored anything passed by the caller. That is why it once deployed staging code to a host whose file was wrong. The replacement scripts under scripts/deploy do not use that file; the file may still exist on old hosts and can be deleted.

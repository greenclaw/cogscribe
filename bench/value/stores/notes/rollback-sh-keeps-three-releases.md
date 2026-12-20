---
name: rollback-sh-keeps-three-releases
description: "Each depot host keeps the last three release directories under /srv/ph/releases; rollback.sh can only go back that far."
metadata:
  node_type: memory
  type: reference
---

On each depot host /srv/ph/releases holds the three most recent release directories, and `current` is a symlink to one of them. rollback.sh can move the symlink only among those three. Older releases are pruned right after a successful deploy; a rollback to the fourth release back means redeploying from git. The deploy keeps a fourth directory only during the run, then removes it.

---
name: handheld-sync-agent-ini-only
description: "The handheld sync agent takes all its settings from /etc/parcelhub/handheld.ini and ignores environment variables entirely."
metadata:
  node_type: memory
  type: reference
---

The sync agent on the handhelds (handheld/sync.py) reads every setting from /etc/parcelhub/handheld.ini and nothing else; environment variables and command-line options are ignored, because the vendor's shell wrapper does not pass them. To test a change locally, edit a copy of the file and point the agent at it with the `--ini` flag that only the desktop build has. The depot-side tools use a different, layered configuration.

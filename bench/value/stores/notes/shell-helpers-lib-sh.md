---
name: shell-helpers-lib-sh
description: "Shell scripts source scripts/lib.sh for die(), log() and require_cmd(); it disables shellcheck SC2155 at the top on purpose."
metadata:
  node_type: memory
  type: reference
---

scripts/lib.sh defines die (prints to stderr and exits 1), log (timestamped line to stderr) and require_cmd (checks a binary is on PATH and names the missing one). Every script under scripts/ starts with set -euo pipefail and then sources it via a path relative to BASH_SOURCE. SC2155 (declare and assign separately) is disabled in the file header because the helpers use local x=$(...) idiomatically and the status was never used. All other shellcheck rules stay on.

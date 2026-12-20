---
name: shell-review-checklist
description: "Reviewing a .sh change: set -euo pipefail present, no unchecked cd, mktemp cleaned by trap, and shellcheck clean without new disables."
metadata:
  node_type: memory
  type: reference
---

For any change under scripts/ reviewers check four things. First, the header has set -euo pipefail. Second, a cd is followed by || die or lives in a subshell. Third, anything made with mktemp is removed by a trap on EXIT. Fourth, shellcheck output is clean and no new 'shellcheck disable' lines are added without a comment. A fifth, informal check: the script prints what it is about to do before doing it, since people run these by hand on production hosts and need to see the plan.

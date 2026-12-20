---
name: shfmt-two-space-indent
description: "Shell scripts are formatted with shfmt, two-space indent, `-ci`; reviewers will not discuss style beyond that."
metadata:
  node_type: memory
  type: feedback
---

Format all shell scripts with `shfmt -i 2 -ci -bn` before committing.
**Why:** a three-week argument about tabs versus spaces in January 2026 ended with the user choosing the tool's output as the only style authority.
**How to apply:** do not hand-adjust formatting and do not comment on style in review once shfmt is clean. `make fmt` runs it on every .sh file under scripts/ and tools/.

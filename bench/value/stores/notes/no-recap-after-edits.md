---
name: no-recap-after-edits
description: "After editing files, do not restate the diff; say only what was changed in one line and what was run."
metadata:
  node_type: memory
  type: feedback
---

After an edit, give one line on what changed and one on what was run to check it.
**Why:** the user reads the diff in the editor anyway; recaps of the diff doubled the length of replies and buried the one open question.
**How to apply:** write "Changed X in tools/foo.py; ran make t, 41 passed." Mention a risk only if the diff itself does not show it.

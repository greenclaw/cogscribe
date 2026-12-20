---
name: linkwatch-advisory-only
description: "The docs link checker linkwatch always exits 0 and posts its findings as a PR comment; it never fails the build."
metadata:
  node_type: memory
  type: reference
---

linkwatch checks the links in docs/ and in runbook exports. It always exits 0 and posts its findings as one comment on the PR; the build is never red because of it. External sites flake, and in 2026-02 a partner's maintenance page failed three releases in a row, which is why it was made advisory. Review the comment, fix internal links, ignore external timeouts that disappear on a second look.

---
name: dependabot-weekly-limit
description: "Dependabot opens at most 3 PRs weekly on Monday, grouped by ecosystem; security updates bypass the limit and are labelled urgent."
metadata:
  node_type: memory
  type: reference
---

.github/dependabot.yml targets requirements/*.in for pip and the workflow files for actions. Version updates are weekly, Monday 06:00, capped at 3 open PRs, grouped as 'pip-minor' and 'actions'. Security updates ignore the cap and carry the label 'urgent'; the review-duty person looks at those first. Major versions are ignored for reportlab and jinja2, because those two broke output in past upgrades (spacing in 2025, a changed autoescape default in a spike). Merge only after make check passes on the PR branch.

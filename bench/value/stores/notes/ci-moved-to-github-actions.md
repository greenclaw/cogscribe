---
name: ci-moved-to-github-actions
description: "The team left Jenkins for GitHub Actions on 9 March 2026; the self-hosted runner keeps the old Jenkins box's depot network access."
metadata:
  node_type: memory
  type: project
---

On 9 March 2026 CI moved from a self-hosted Jenkins to GitHub Actions. **Why:** Jenkins job definitions lived in the web UI, nobody could review changes to them, and a plugin update broke the nightly job twice in a quarter. **What stayed:** one self-hosted runner, on the old Jenkins machine, because only that host reaches the depot network for the handheld wheel build. **How to apply:** workflows are in .github/workflows/; jobs needing depot access carry runs-on: [self-hosted, depot]. Everything else uses the hosted ubuntu runners.

---
name: prefer-small-scripts
description: "Solve tool needs with a script of under about 150 lines before introducing a framework or a package layout."
metadata:
  node_type: memory
  type: feedback
---

Default to a single script under about 150 lines with a `main()` and argparse.
**Why:** the monorepo already has fourteen tools; the ones that grew a package layout and plugin system (two of them) took the longest to onboard anyone to and now have one maintainer each.
**How to apply:** only split into modules once a file passes roughly 400 lines or two tools need the same code, and then move the shared part into common/.

---
name: jinja-strict-undefined
description: "Every Jinja Environment in the repo is built through tools/common/jinja.py, which sets StrictUndefined and autoescape for html."
metadata:
  node_type: memory
  type: feedback
---

Never construct jinja2.Environment directly. **Why:** the default Undefined renders a missing variable as an empty string; a roster badge printed with no company name for a full day in May 2026 because a context key was renamed. Autoescape also protects the HTML preview from names containing angle brackets. **How to apply:** call make_env(template_dir) from tools/common/jinja.py; it returns a configured environment with trim_blocks on. A test in tests/test_templates.py greps for 'Environment(' to catch direct use.

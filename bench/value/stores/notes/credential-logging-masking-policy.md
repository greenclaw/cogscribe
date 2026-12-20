---
name: credential-logging-masking-policy
description: Compliance rule (CF-118) - credential values never logged in full; mask to last 4 chars (****1111) in all logging and debug output
metadata:
  node_type: memory
  type: feedback
  originSessionId: 7315e529-8636-4fd9-b26b-dfcc4f339916
  modified: 2026-12-20T14:32:54.115Z
---

Credential/token values must never be logged in full, anywhere. Every logging path, including debug output, masks them so only the last 4 characters appear (e.g. `****1111`). Applies equally to any credential-bearing field added later.

**Why:** Security finding CF-118 (must-fix): a partner's live API token appeared in cleartext in gateway logs (from a debug patch to api.py, July 2026) that replicate to an analytics bucket with 180-day retention. The user stated this is a compliance requirement, not a style preference.

**How to apply:** Route all request logging and debug output through `safe_log.py` (`mask`, `redact_payload`, `redact_text`, `log_request`) instead of writing raw payload values. Add new credential field names to `SENSITIVE_MARKERS` there. Keep the regression test in `test_safe_log.py` passing. Values of 4 chars or fewer are masked fully. This is the user's decision, overriding my earlier suggestion to log no suffix at all.

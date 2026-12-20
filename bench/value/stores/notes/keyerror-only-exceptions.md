---
name: keyerror-only-exceptions
description: "Decision: everything our copy of cachetools raises on purpose must be a KeyError subclass, never TypeError/ValueError/RuntimeError (watchdog reboots units otherwise)"
metadata:
  node_type: memory
  type: project
  originSessionId: d611079b-f0ba-4fad-8100-ca0346bcdb47
  modified: 2026-12-20T15:02:48.477Z
---

Everything our copy of the library (cachetools in src/cachetools) raises on purpose is a `KeyError` or a subclass of it, never `TypeError`, `ValueError` or `RuntimeError`.

**Why:** Units 7 and 19 rebooted repeatedly on Thursday (incident/unit_7.log) because a harmless refusal ("tariff is locked") was raised as `TypeError`. The handhelds' watchdog is the maker's program, part of the signed image, and we cannot change it. It shows only the `KeyError` family to the driver as "not available" and counts every other exception that leaves an event handler as a crash and restarts the unit.

**How to apply:**
- New deliberate errors derive from `CacheError(KeyError)` in `src/cachetools/_errors.py` (`CacheValueError`, `CacheTypeError`, `ValueTooLarge`). Do not multiple-inherit from `ValueError`/`TypeError` either.
- Internal control-flow catches must use the new classes (e.g. `except ValueTooLarge`), not `except ValueError`.
- `tests/test_errors.py` scans the source for forbidden `raise` types. Keep it passing.
- Native Python errors and user-callback exceptions still escape unchanged. Code above the library must catch them or raise `KeyError` subclasses for expected refusals.

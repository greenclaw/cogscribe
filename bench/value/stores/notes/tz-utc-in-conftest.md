---
name: tz-utc-in-conftest
description: "conftest.py sets TZ=UTC and calls time.tzset() at session start; never rely on local time zone in tests."
metadata:
  node_type: memory
  type: feedback
---

tests/conftest.py has an autouse session fixture that sets os.environ['TZ']='UTC' and calls time.tzset(). **Why:** a month-boundary test in the reports package passed for the developer in a UTC+1 zone and failed on CI for a week in June 2026, because the code used naive local midnight. **How to apply:** write tests with explicit aware datetimes, and if you need another zone use zoneinfo.ZoneInfo('Europe/Berlin') inside the test only. Do not edit TZ in individual tests; it leaks into later ones.

---
name: kestrel-test-account-sandbox
description: "The Kestrel sandbox returns fake tracking numbers starting TEST and resets on the first of the month; labels from it do not scan."
metadata:
  node_type: memory
  type: reference
---

The Kestrel sandbox issues tracking numbers beginning `TEST` and wipes its data on the first of each month. Its labels print fine but carry a diagonal 'SAMPLE' watermark and are never accepted at a depot. The sandbox URL is https://sandbox.kestrel.example.com/v2/. Integration tests that touch it live under `tests/integration/kestrel/` and are skipped unless `RUN_SANDBOX=1`; they fail on the first day of the month when the account is being reset.

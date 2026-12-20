---
name: no-pii-in-server-logs
description: "Server logs carry order and parcel codes only; names, addresses and phone numbers must not appear, not even at DEBUG level."
metadata:
  node_type: memory
  type: feedback
---

Log parcel codes, order references and counts, never recipient names, street addresses or phone numbers. **Why:** logs are copied into support tickets and to a shared drive with wider access than the databases; in July 2026 a DEBUG line in the partner adapter dumped a full payload, and it took a week to find and scrub the copies. **How to apply:** log the code and the field name that failed, for example 'order K7P2 missing postcode'. A test in tests/test_log_hygiene.py runs the feed against the small fixture with DEBUG on and fails if any fixture name appears in the output.

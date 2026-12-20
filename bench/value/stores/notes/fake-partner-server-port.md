---
name: fake-partner-server-port
description: "tests/fakes/partner_server.py starts an http.server on 127.0.0.1:8765 for partner push tests; run it with the net marker only."
metadata:
  node_type: memory
  type: reference
---

VCR-style cassettes were dropped in April 2026 because they stored real-looking payloads and went stale. Instead, tests/fakes/partner_server.py runs a small http.server on 127.0.0.1:8765 in a thread, records each request in a list and answers with a canned status chosen by a header, X-Fake-Status. The fixture partner_server yields the recorded list. Tests using it carry the net marker and the socket guard allows loopback only. If port 8765 is busy locally, set FAKE_PARTNER_PORT.

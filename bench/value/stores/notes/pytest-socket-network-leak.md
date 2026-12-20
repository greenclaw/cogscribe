---
name: pytest-socket-network-leak
description: "pytest-socket blocks all network except loopback by default since a test hit a real host in March 2026."
metadata:
  node_type: memory
  type: project
---

In March 2026 a test for the partner client forgot to mock requests and sent a real POST to a staging endpoint. Nothing broke, but the staging partner account got a stray order. **Why we block:** tests must never reach out; a developer laptop on VPN made it invisible. **How to apply:** conftest enables pytest-socket with allow_hosts=['127.0.0.1']; a test that needs the fake server carries @pytest.mark.net. If you see SocketBlockedError, you are missing a mock, not a marker.

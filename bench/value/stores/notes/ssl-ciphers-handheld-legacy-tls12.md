---
name: ssl-ciphers-handheld-legacy-tls12
description: "Older handheld firmware only speaks TLS 1.2 with ECDHE-RSA suites; keep TLS 1.2 enabled in nginx until the last unit is retired"
metadata:
  node_type: memory
  type: reference
---

Fourteen handhelds still run firmware 3.1, which supports only TLS 1.2 with ECDHE-RSA-AES128-GCM-SHA256 or the AES256 variant. nginx ssl_protocols therefore stays at 'TLSv1.2 TLSv1.3'. A security scanner in 2026-10 complained about 1.2; the answer is documented in docs/ops/tls.md and the finding was accepted until the 3.1 units are replaced (budget approved for spring 2027). Before tightening any cipher list, replay the handshake with `openssl s_client -tls1_2 -cipher ECDHE-RSA-AES128-GCM-SHA256`.

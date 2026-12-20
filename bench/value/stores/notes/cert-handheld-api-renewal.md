---
name: cert-handheld-api-renewal
description: "The TLS cert for api.parcelhub.example.com is renewed by hand-triggered certbot every 60 days, not on a timer"
metadata:
  node_type: memory
  type: reference
---

The certificate for api.parcelhub.example.com is issued by certbot on ph-app01. The renewal timer was removed in 2026-01 after it silently failed twice, so renewal is now a calendar item: run `certbot renew` then `systemctl reload nginx` on the 1st of every second month (next: 2027-01-01). The handheld firmware pins the issuer, not the key, so a re-issue does not need a firmware push. Check expiry with `openssl s_client -connect api.parcelhub.example.com:8443 | openssl x509 -noout -enddate`.

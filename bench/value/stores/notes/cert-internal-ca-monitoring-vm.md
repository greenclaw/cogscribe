---
name: cert-internal-ca-monitoring-vm
description: "Grafana and the CUPS web UI use certificates from the small internal CA in ops/ca/; they expire every 13 months"
metadata:
  node_type: memory
  type: reference
---

Internal-only services (Grafana, the CUPS web interface, the monitoring VM) use certificates issued by a small internal CA kept in ops/ca/ in the repo, with the CA key on an encrypted USB stick held by the infra lead. Certificates are valid for 13 months. Current expiries: Grafana 2027-01-20, CUPS 2027-03-02. Reissue with ops/ca/issue.sh <name>, which prints the install steps. Browsers on new laptops need the CA certificate imported once; that is the explanation for 'your connection is not private' on a fresh machine.

---
name: domain-and-dns-registrar-renewal
description: "parcelhub.example.com's registrar renewal is 2027-02-28 on auto-renew; the card on file expires 2026-12 and needs replacing"
metadata:
  node_type: memory
  type: reference
---

The domain used for the API and mail is registered at the registrar's web portal (login in the password manager, shared 'infra' vault). Renewal date is 2027-02-28, on auto-renew, and the card on file expires at the end of 2026-12, so the card has to be replaced before then; the finance contact holds the new one. DNS zone edits are made in the same portal, with a TTL of 300 s for api and 3600 for everything else. Before changing a record, copy the old value into the change ticket.

---
name: address-po-box-routing
description: "Addresses flagged po_box=1 by addrcheck cannot go by Brisa or Kestrel; route them to Norvik Post."
metadata:
  node_type: memory
  type: reference
---

`addrcheck` sets `po_box=1` when the street line matches a box pattern in any of our four languages. Brisa and Kestrel are couriers and refuse these at pickup. The rule lives in `carriers/select.py` as a hard filter ahead of price ranking, so a cheaper courier never gets picked. A box address with weight over 2 kg cannot ship at all; ops contacts the customer for a street address.

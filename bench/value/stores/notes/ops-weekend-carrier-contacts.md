---
name: ops-weekend-carrier-contacts
description: "Weekend escalation: Brisa duty desk is closed Sundays; Kestrel hub phone answers until 18:00 Saturday; Norvik has no weekend line."
metadata:
  node_type: memory
  type: reference
---

Weekend escalation options are thin. Brisa's duty desk is closed on Sundays, and on Saturday it closes at 14:00. Kestrel's hub phone is answered until 18:00 Saturday. Norvik has no weekend line at all; email is read Monday. Anything that cannot wait goes to the on-call engineer, who can pause manifest uploads (`touch /srv/drops/HOLD`) but cannot change a carrier booking. The contact numbers are on the partner sheet in `docs/partners/contacts.md`, which is kept current by Sven's shift leads.

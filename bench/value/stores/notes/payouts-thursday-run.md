---
name: payouts-thursday-run
description: "The payout job runs Thursdays at 14:00 UTC and the bank file goes out Friday morning; moving the run needs the partner agreement."
metadata:
  node_type: memory
  type: project
---

`payouts/run.py` is scheduled Thursday 14:00 UTC and writes the bank file `payouts/out/YYYY-MM-DD.xml`; finance uploads it Friday morning.

**Why:** partner contracts promise payment by Friday end of day, and the bank's cutoff is 11:00 on Fridays.

**How to apply:** if Thursday's run fails, rerun the same day; a Friday rerun misses the bank cutoff and breaches the contract by one business day.

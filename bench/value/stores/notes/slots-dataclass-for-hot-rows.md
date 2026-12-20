---
name: slots-dataclass-for-hot-rows
description: "Dataclasses created per scan or per line use slots=True; on the 180k-line statement run this saved 38 MB and 9 percent of time."
metadata:
  node_type: memory
  type: reference
---

Python 3.11 lets @dataclass(slots=True) drop the per-instance dict. In billingkit/model.py the InvoiceLine class is created 180k times in a month-end run; adding slots saved 38 MB resident and 9 percent runtime (measured 2 November 2026). Customer and Invoice classes are few, so they stay as plain dataclasses to keep things simple. Remember that slots classes cannot get new attributes at runtime, which broke one test that attached a debug field; the test now subclasses. Handheld models do not use slots because of the 3.9 runtime.

---
name: typeddict-for-feed-rows
description: "Feed rows are TypedDicts in tools/orderfeed/types.py, not dataclasses, because they are serialized straight to JSON and csv."
metadata:
  node_type: memory
  type: reference
---

tools/orderfeed/types.py defines OrderRow and LineRow as TypedDicts. Dataclasses were tried first, but every consumer immediately called asdict() to write JSON or feed csv.DictWriter, and nested lines doubled the cost. TypedDict gives mypy the field names with no conversion code, and rows are plain dicts at runtime, so json.dumps works. The cost is that defaults are not enforced: normalize.py builds every row through make_order_row(), which fills optional keys with None.

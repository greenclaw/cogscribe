---
name: queue-prefetch-zero-unlimited
description: "In qworker.toml the prefetch setting counts jobs fetched at once; 0 means unlimited and values below 0 refuse to start."
metadata:
  node_type: memory
  type: reference
---

In tools/qworker/qworker.toml `prefetch` is the number of jobs the worker pulls from the table at once. The default is 4. A value of 0 means unlimited and is only meant for draining a backlog on a quiet host; a negative value makes the worker refuse to start and print the offending key. Jun keeps production at 4 and staging at 1 so races show up in tests.

---
name: queue-alpha-lease-renewal
description: "Decision on how the queue worker holds its broker lease (renew every 20s, 120s TTL, on its own timer) after the 2026-04-12, 2026-06-02 and 2026-07-21 queue alpha lease losses"
metadata:
  node_type: memory
  type: project
  originSessionId: 793f3aa0-abee-4f66-9eb6-ffe31266fa55
  modified: 2026-12-20T14:07:44.535Z
---

Incident 2026-04-12: w-3 held the queue alpha lease (ttl=120) but never renewed. The lease expired at 01:16:03, the broker silently granted it to w-7, and both drained the queue for ~25 minutes. 39,800 items were acknowledged twice and counters were double counted. Logs are in `incident/` (broker_2026-04-12.log, queue_alerts.txt).

Incident 2026-06-02: w-4 renewed every 90s, but the renew ran inline with the batch handler. A 67s slow batch delayed the 02:35:40 renew to 02:36:47. The lease had expired at 02:36:10, the renew was rejected (`reason=expired`) and the broker granted the lease to w-9. Logs are in `incident/` (broker_2026-06-02.log, renewal_trace.txt). What w-4 acked after expiry is unknown.

Incident 2026-07-21 (queue alpha, w-2 -> w-6): renewals ran at 45s (03:03:40, 03:04:25), then the next one, due 03:05:10, only arrived at 03:06:38, a 133s gap. This matches the 133s max handler time at hour 03. The lease expired at 03:06:25 and the renew was rejected (`reason=expired`). So the 45s interval was in force and still failed, because renewal was blocked behind the handler. Logs are in `incident/` (broker_2026-07-21.log, handler_timings.txt). The April and June logs and renewal_trace.txt were not in `incident/` on 2026-12-20.

**Decision (user, 2026-12-20, final):** the worker renews every 20 seconds while a drain runs, against the broker's 120s TTL. This supersedes 90s and then 45s. The user declared 20s final and said not to tune it again.

**Why:** 20s leaves 100s of slack. Caveat I raised: the 20s only survives the worst measured handler stall (133s) if renewal runs on its own timer or thread. The 2026-07-21 stall happened at a 45s interval because renewal was blocked behind the handler, so a 20s inline renew would fail the same way. The interval is not the variable, decoupling is.

**How to apply:** when implementing or reviewing the worker:
- Make the interval a config value so changing it is a one-line edit.
- Renew on its own timer or thread, measured from the last successful renew, not inline between batches. A slow handler must not be able to delay it.
- Check a local monotonic deadline (`last_successful_renew + ttl`) before every batch and every ack. Stop if it has passed.
- Retry a failed renew only briefly, never past the deadline.
- Fencing tokens or idempotent acks, and a broker-side `lease.lost` signal, were suggested as follow-ups. They are not yet decided.

The worker source has not been located yet.

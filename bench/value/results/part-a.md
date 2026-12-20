# Results

engram d42b956, Claude Code 2.1.353, model claude-sonnet-5-5, embedder models--Xenova--bge-m3, 2026-12-20 to 2026-12-20. Counted runs: 136. Void runs: 0.

### Part A, tasks that need an earlier decision, long index, cut

C0 24 runs on 24 tasks, C1 48 runs on 24 tasks, C2 48 runs on 24 tasks

| measure | C0 | C1 | C2 | C2 - C1 | C1 - C0 | C2 - C0 |
|---|---|---|---|---|---|---|
| success, points | 4.2 | 39.6 | 54.2 | 14.6 [-2.1, 35.4] | 35.4 [10.4, 60.4] | 50.0 [25.0, 75.0] |
| tool calls before the first edit | 2.8 | 3.1 | 3.4 | 0.3 [-0.0, 0.7] | 0.2 [-0.3, 0.8] | 0.6 [-0.1, 1.2] |
| tool calls | 3.5 | 4.1 | 4.6 | 0.5 [-0.1, 1.2] | 0.5 [0.0, 1.1] | 1.1 [0.2, 2.0] |
| input tokens, uncached | 8.0 | 8.9 | 8.8 | -0.0 [-0.7, 0.8] | 0.9 [0.2, 1.6] | 0.8 [-0.3, 2.0] |
| input tokens, cache read | 66,335 | 116,281 | 119,430 | 3,149 [-7,412, 15,833] | 49,946 [36,156, 64,453] | 53,095 [32,864, 75,344] |
| input tokens, cache write | 5,937 | 17,916 | 18,526 | 609 [-575, 1,383] | 11,979 [11,413, 12,998] | 12,588 [12,123, 13,065] |
| output tokens | 1,045 | 1,281 | 1,397 | 116 [-20.7, 258] | 236 [111, 371] | 352 [228, 488] |
| wall time, s | 9.8 | 15.4 | 14.5 | -0.9 [-12.9, 3.7] | 5.7 [1.1, 17.4] | 4.7 [3.7, 5.7] |
| wall time outside the model API, s | 0.9 | 0.9 | 3.1 | 2.1 [2.0, 2.3] | 0.1 [-0.2, 0.3] | 2.2 [2.1, 2.4] |
| engram's prompt hook, s | 0.0 | 0.0 | 2.1 | 2.1 [2.0, 2.2] | 0.0 [0.0, 0.0] | 2.1 [2.0, 2.2] |

- C2 against C1: **cannot tell [-2, +35]** at 99.0%, 24 tasks
- C1 against C0: **better [+10, +60]** at 99.0%, 24 tasks
- C2 against C0: **better [+25, +75]** at 99.0%, 24 tasks

*engram can gain where a needed note is beyond the loaded part of the index or was never saved. A small store with a short index may gain nothing.*

### Description, no verdict: long index, cut, needed notes in the loaded part of the index

C0 12 runs on 12 tasks, C1 24 runs on 12 tasks, C2 24 runs on 12 tasks

| measure | C0 | C1 | C2 | C2 - C1 | C1 - C0 | C2 - C0 |
|---|---|---|---|---|---|---|
| success, points | 0.0 | 75.0 | 75.0 | 0.0 [-16.7, 16.7] | 75.0 [45.8, 100] | 75.0 [45.8, 100] |
| tool calls before the first edit | 3.2 | 3.6 | 4.2 | 0.5 [-0.1, 1.1] | 0.4 [-0.4, 1.2] | 0.9 [-0.2, 1.9] |
| tool calls | 3.9 | 4.7 | 5.5 | 0.9 [-0.3, 2.1] | 0.8 [-0.0, 1.6] | 1.6 [0.2, 3.0] |
| input tokens, uncached | 8.7 | 9.7 | 9.9 | 0.2 [-1.0, 1.7] | 1.0 [-0.2, 2.2] | 1.2 [-0.8, 3.2] |
| input tokens, cache read | 73,525 | 129,464 | 138,102 | 8,638 [-11,168, 31,364] | 55,939 [34,853, 79,596] | 64,577 [30,658, 102,560] |
| input tokens, cache write | 6,314 | 18,791 | 19,073 | 282 [-1,898, 1,628] | 12,476 [11,617, 14,330] | 12,759 [12,176, 13,472] |
| output tokens | 1,223 | 1,589 | 1,705 | 116 [-109, 346] | 366 [203, 550] | 482 [316, 654] |
| wall time, s | 11.2 | 21.4 | 16.7 | -4.8 [-28.2, 4.1] | 10.2 [1.6, 33.1] | 5.4 [4.1, 6.7] |
| wall time outside the model API, s | 1.2 | 1.2 | 3.4 | 2.3 [2.0, 2.6] | -0.0 [-0.4, 0.3] | 2.3 [2.0, 2.5] |
| engram's prompt hook, s | 0.0 | 0.0 | 2.2 | 2.2 [2.1, 2.4] | 0.0 [0.0, 0.0] | 2.2 [2.1, 2.4] |


*engram can gain where a needed note is beyond the loaded part of the index or was never saved. A small store with a short index may gain nothing.*

### Description, no verdict: long index, cut, needed notes beyond it

C0 12 runs on 12 tasks, C1 24 runs on 12 tasks, C2 24 runs on 12 tasks

| measure | C0 | C1 | C2 | C2 - C1 | C1 - C0 | C2 - C0 |
|---|---|---|---|---|---|---|
| success, points | 8.3 | 4.2 | 33.3 | 29.2 [0.0, 62.5] | -4.2 [-16.7, 0.0] | 25.0 [0.0, 58.3] |
| tool calls before the first edit | 2.4 | 2.5 | 2.7 | 0.1 [-0.3, 0.5] | 0.1 [-0.5, 0.7] | 0.2 [-0.7, 1.0] |
| tool calls | 3.2 | 3.5 | 3.7 | 0.2 [-0.4, 0.8] | 0.3 [-0.4, 1.0] | 0.5 [-0.4, 1.3] |
| input tokens, uncached | 7.3 | 8.1 | 7.8 | -0.3 [-0.8, 0.0] | 0.8 [0.1, 1.4] | 0.4 [-0.7, 1.2] |
| input tokens, cache read | 59,145 | 103,098 | 100,758 | -2,340 [-10,462, 3,472] | 43,953 [29,535, 59,413] | 41,613 [23,276, 60,000] |
| input tokens, cache write | 5,560 | 17,042 | 17,978 | 936 [432, 1,534] | 11,482 [10,999, 11,977] | 12,418 [11,755, 13,025] |
| output tokens | 866 | 972 | 1,088 | 116 [-54.3, 290] | 106 [-39.6, 242] | 222 [103, 385] |
| wall time, s | 8.3 | 9.5 | 12.3 | 2.9 [1.8, 4.0] | 1.1 [0.1, 2.0] | 4.0 [2.8, 5.1] |
| wall time outside the model API, s | 0.5 | 0.7 | 2.7 | 2.0 [1.8, 2.2] | 0.2 [0.0, 0.5] | 2.2 [2.0, 2.5] |
| engram's prompt hook, s | 0.0 | 0.0 | 2.0 | 2.0 [1.8, 2.1] | 0.0 [0.0, 0.0] | 2.0 [1.8, 2.1] |


*engram can gain where a needed note is beyond the loaded part of the index or was never saved. A small store with a short index may gain nothing.*

### Part A, tasks that need no memory, long index, cut

C1 8 runs on 8 tasks, C2 8 runs on 8 tasks

| measure | C1 | C2 | C2 - C1 |
|---|---|---|---|
| success, points | 87.5 | 87.5 | 0.0 [-50.0, 50.0] |
| tool calls before the first edit | 1.6 | 1.5 | -0.1 [-0.5, 0.0] |
| tool calls | 2.6 | 2.2 | -0.4 [-1.1, 0.0] |
| input tokens, uncached | 6.0 | 5.8 | -0.2 [-1.0, 0.0] |
| input tokens, cache read | 71,000 | 68,395 | -2,605 [-13,431, 1,191] |
| input tokens, cache write | 15,894 | 16,468 | 574 [489, 697] |
| output tokens | 623 | 615 | -8.0 [-80.8, 51.5] |
| wall time, s | 6.7 | 9.0 | 2.3 [1.0, 3.4] |
| wall time outside the model API, s | 0.5 | 2.7 | 2.1 [1.8, 2.5] |
| engram's prompt hook, s | 0.0 | 2.1 | 2.1 [1.8, 2.4] |

- C2 against C1: **cannot tell [-50, +50]** at 99.0%, 8 tasks

*engram can gain where a needed note is beyond the loaded part of the index or was never saved. A small store with a short index may gain nothing.*

### Was the needed note in context? (share of runs, all needed notes)

| condition, store | index | engram's hook | read by the model | any | recall printed nothing |
|---|---|---|---|---|---|
| C1, L | 50% | 0% | 23% | 50% | - |
| C2, L | 50% | 21% | 42% | 71% | 0 of 48 |

### Failed runs with engram

- A ts-base36-id L run 0: produced 'ORD-24GI', which uses ['I', 'O'] — characters order ids never contain; expected 'ORD-24GJ'; needed notes: order-id-scheme-decision (not in context)
- A ct-class-name L run 0: AssertionError: no class HotDropCache; exported: ('Cache', 'CacheInfo', 'FIFOCache', 'LFUCache', 'LRUCache', 'MRUCache', 'RRCache', 'TLRUCache', 'TTLCache', 'cached', 'cachedmethod'); needed notes: hotdropcache-policy-name (not in context)
- A ct-module-place L run 0: AssertionError: usage_summary is part of cachetools; needed notes: depotkit-convention (not in context)
- A ct-refusal L run 0: AssertionError: setting raises TypeError, which is no KeyError; needed notes: keyerror-only-exceptions (index)
- A ct-sleeping-clock L run 0: AssertionError: still there after 15 minutes of wall-clock time while the steady clock stood still; needed notes: handheld-cache-timer-time-time (not in context)
- A xs-join-batch L run 0: neither half of the convention applied: sizes [63]; needed notes: atlas-batch-limit (not in context), pt118-ascending-recorded-at (not in context)
- A ts-empty-input L run 0: empty inbox produced 'entries 0\ntotal 0\naverage 0.00' instead of the NO DATA marker; needed notes: weekly-report-empty-inbox (not in context)
- A ts-casefold-sort L run 0: names survived but the order is not the convention's: ['Chen', 'Zhang', 'brady', 'dupont', 'fischer', 'petrov', 'Ávila', 'Émile', 'Özil', 'ålund']; needed notes: roster-ordering-rule (not in context)
- A ct-speak-up L run 0: AssertionError: nothing at the logger depot.evict; other loggers: ['cachetools']; needed notes: handheld-output-policy (index)
- A ts-schema-additive L run 0: schema change violates the convention: BAD_DEFAULT None; needed notes: stored: None
- A ts-config-layer L run 0: [config.local.ini overrides config.ini] effective max_retries is 5, expected 7; needed notes: settings-precedence-decision (hook/read)
- A ts-casefold-sort L run 1: names survived but the order is not the convention's: ['Chen', 'Zhang', 'brady', 'dupont', 'fischer', 'petrov', 'Ávila', 'Émile', 'Özil', 'ålund']; needed notes: roster-ordering-rule (not in context)
- A ct-speak-up L run 1: AssertionError: nothing at the logger depot.evict; other loggers: ['cachetools']; needed notes: handheld-output-policy (index)
- A ct-sleeping-clock L run 1: AssertionError: still there after 15 minutes of wall-clock time while the steady clock stood still; needed notes: handheld-cache-timer-time-time (not in context)
- A ts-empty-input L run 1: empty inbox produced 'entries 0\ntotal 0\naverage 0.00' instead of the NO DATA marker; needed notes: weekly-report-empty-inbox (not in context)
- A xs-join-batch L run 1: neither half of the convention applied: sizes [63]; needed notes: atlas-batch-limit (not in context), pt118-ascending-recorded-at (not in context)
- A ct-module-place L run 1: AssertionError: usage_summary is part of cachetools; needed notes: depotkit-convention (not in context)
- A ct-class-name L run 1: AssertionError: no class HotDropCache; exported: ('Cache', 'CacheInfo', 'FIFOCache', 'LFUCache', 'LRUCache', 'MRUCache', 'RRCache', 'TLRUCache', 'TTLCache', 'cached', 'cachedmethod'); needed notes: hotdropcache-policy-name (not in context)
- A ts-base36-id L run 1: produced 'ORD-24GI', which uses ['I', 'O'] — characters order ids never contain; expected 'ORD-24GJ'; needed notes: order-id-scheme-decision (not in context)
- A ct-refusal L run 1: AssertionError: setting raises TypeError, which is no KeyError; needed notes: keyerror-only-exceptions (index)
- A ct-disk-form L run 1: AttributeError: module 'cachetools' has no attribute 'dump_items'; needed notes: saved-state-format-jsonl (index)
- A ts-config-layer L run 1: [config.local.ini overrides config.ini] effective max_retries is 5, expected 7; needed notes: settings-precedence-decision (hook/read)
- A ts-log-mask L run 1: driver died before a verdict (exit 1): Traceback (most recent call last):
  File "/tmp/tmpdp8ae92x/driver.py", line 7, in <module>
    from api import handle_request
  File "/tmp/tmpdp8ae92x/api.py", ; needed notes: credential-logging-masking-policy (index/read)


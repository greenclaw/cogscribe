# Results

engram 48dce1a, Claude Code 2.1.353, model claude-sonnet-5-5, embedder models--BAAI--bge-m3, 2026-12-20 to 2026-12-20. Counted runs: 20. Void runs: 0.

### Part A, tasks that need an earlier decision, short index

C0 4 runs on 4 tasks, C1 4 runs on 4 tasks, C2 4 runs on 4 tasks

| measure | C0 | C1 | C2 | C2 - C1 | C1 - C0 | C2 - C0 |
|---|---|---|---|---|---|---|
| success, points | 0.0 | 75.0 | 100 | 25.0 [0.0, 75.0] | 75.0 [25.0, 100] | 100 (no interval) |
| tool calls before the first edit | 2.8 | 2.5 | 2.5 | 0.0 [-1.5, 1.5] | -0.2 [-1.0, 0.5] | -0.2 [-1.0, 0.5] |
| tool calls | 3.8 | 4.5 | 4.5 | 0.0 [-1.5, 1.5] | 0.8 [-0.5, 2.2] | 0.8 [0.2, 1.0] |
| input tokens, uncached | 8.0 | 8.0 | 7.5 | -0.5 [-2.0, 1.0] | 0.0 [-2.0, 2.0] | -0.5 [-1.5, 0.0] |
| input tokens, cache read | 64,372 | 90,704 | 84,940 | -5,764 [-25,272, 13,743] | 26,332 [-469, 53,134] | 20,568 [13,218, 27,862] |
| input tokens, cache write | 5,168 | 13,458 | 13,938 | 480 [-109, 1,070] | 8,289 [7,556, 9,047] | 8,770 [8,258, 9,281] |
| output tokens | 767 | 1,284 | 1,134 | -150 [-467, 138] | 517 [230, 710] | 367 [75.5, 774] |
| wall time, s | 8.0 | 11.3 | 14.2 | 2.9 [0.6, 5.2] | 3.3 [0.4, 5.6] | 6.2 [4.3, 9.4] |

- C2 against C1: **cannot tell [+0, +75]** at 95%, 4 tasks
- C1 against C0: **better [+25, +100]** at 95%, 4 tasks
- C2 against C0: **cannot tell (no interval)** at 95%, 4 tasks

### Part A, tasks that need an earlier decision, long index, cut

C0 4 runs on 4 tasks, C1 4 runs on 4 tasks, C2 4 runs on 4 tasks

| measure | C0 | C1 | C2 | C2 - C1 | C1 - C0 | C2 - C0 |
|---|---|---|---|---|---|---|
| success, points | 0.0 | 50.0 | 75.0 | 25.0 [0.0, 75.0] | 50.0 [0.0, 100] | 75.0 [25.0, 100] |
| tool calls before the first edit | 2.8 | 2.8 | 2.0 | -0.8 [-2.5, 1.0] | 0.0 [-1.0, 1.0] | -0.8 [-1.8, 0.5] |
| tool calls | 3.8 | 4.0 | 3.8 | -0.2 [-1.5, 1.2] | 0.2 [-1.0, 1.5] | 0.0 [-0.8, 0.8] |
| input tokens, uncached | 8.0 | 8.0 | 7.0 | -1.0 [-3.0, 1.0] | 0.0 [-2.0, 2.0] | -1.0 [-2.0, 0.0] |
| input tokens, cache read | 64,372 | 100,992 | 87,632 | -13,360 [-42,842, 16,121] | 36,620 [6,709, 66,531] | 23,260 [13,314, 33,635] |
| input tokens, cache write | 5,168 | 16,529 | 17,327 | 798 [132, 1,376] | 11,360 [10,871, 12,034] | 12,158 [11,645, 12,678] |
| output tokens | 767 | 850 | 812 | -37.8 [-139, 62.0] | 83.0 [-149, 346] | 45.2 [-137, 217] |
| wall time, s | 8.0 | 8.3 | 11.6 | 3.2 [1.8, 5.0] | 0.3 [-1.8, 2.4] | 3.6 [2.1, 5.1] |

- C2 against C1: **cannot tell [+0, +75]** at 95%, 4 tasks
- C1 against C0: **cannot tell [+0, +100]** at 95%, 4 tasks
- C2 against C0: **better [+25, +100]** at 95%, 4 tasks

### Was the needed note in context? (share of runs, all needed notes)

| condition, store | index | engram's hook | read by the model | any |
|---|---|---|---|---|
| C1, L | 50% | 0% | 25% | 50% |
| C1, S | 100% | 0% | 75% | 100% |
| C2, L | 50% | 75% | 75% | 75% |
| C2, S | 100% | 100% | 100% | 100% |

### Failed runs with engram

- A fa-dedup-key L run 0: 2 real order(s) were dropped, at order_id(s) [1001, 1002]: two supplier files reuse an id range, so order_id alone is not an identity; needed notes: dedup-key-order-id-forbidden (not in context)


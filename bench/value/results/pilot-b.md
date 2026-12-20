# Results

engram a4c5e14, Claude Code 2.1.353, model claude-sonnet-5-5, embedder models--BAAI--bge-m3, 2026-12-20 to 2026-12-20. Counted runs: 8. Void runs: 0.

### Part B, the whole loop (C0 from part A)

C1 4 runs on 4 tasks, C2 4 runs on 4 tasks

| measure | C1 | C2 | C2 - C1 |
|---|---|---|---|
| success, points | 100 | 100 | 0.0 (no interval) |
| tool calls before the first edit | 3.8 | 3.0 | -0.8 [-2.0, 0.5] |
| tool calls | 4.5 | 4.2 | -0.2 [-1.5, 0.8] |
| input tokens, uncached | 8.5 | 8.0 | -0.5 [-1.5, 0.0] |
| input tokens, cache read | 100,059 | 93,542 | -6,516 [-22,986, 2,444] |
| input tokens, cache write | 14,300 | 14,450 | 150 [-846, 949] |
| output tokens | 1,298 | 1,238 | -59.8 [-316, 110] |
| wall time, s | 10.3 | 14.5 | 4.2 [1.6, 7.6] |
| wall time outside the model API, s | 0.5 | 4.9 | 4.4 [2.8, 6.7] |
| engram's prompt hook, s | - | - | - |

- C2 against C1: **cannot tell (no interval)** at 95%, 4 tasks

*engram can gain where a needed note is beyond the loaded part of the index or was never saved. A small store with a short index may gain nothing.*

### Part B: was the fact stored, and what did curation use?

| condition | runs | stored by the last earlier session or curation | curation tokens per run (uncached, cache read, cache write, output) | curation time, s |
|---|---|---|---|---|
| C1 | 4 | 100% | 0.0, 0.0, 0.0, 0.0 | 0.0 |
| C2 | 4 | 100% | 31.0, 821,576, 103,325, 4,520 | 51.0 |


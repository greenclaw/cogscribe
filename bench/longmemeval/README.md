# LongMemEval-S: does bge-m3 find the right session?

**bge-m3 on raw sessions, not Cogscribe's shipped path.** Cogscribe embeds the name, description and first 500 body characters of
curated notes and then filters the hits. This test says nothing about either. No language model is called.

The tool is Cogscribe, called engram until 2026-12-21.

**Result.** On the best-chunk rows bge-m3 is on par with the published figures: any-hit@5 is 97.4% with user turns and with all
turns (int8), where the published ones lie between 95.2% and 96.6%. None of those systems was run here, and their definitions and
inputs differ (below).

Against the one baseline that was run here, plain BM25:

- **Finding at least one right session** (any-hit@5): 97.0% for BM25, 97.4% to 97.7% for bge-m3 on user turns or best chunks.
  The intervals overlap.
- **Finding all of them** (strict@5): 83.0% for BM25, 87.7% to 89.6% for those bge-m3 rows.
- **One vector for a whole session with all turns** does worse: any-hit@5 94.5%. The embedder reads only the first 512 tokens;
  with best chunk the same input gives 97.4%.
- **int8 against fp32** (user turns, one vector): any-hit@5 97.7% and 97.4%, strict@5 88.5% and 89.6%; the intervals overlap.

**Two fp32 rows are missing.** fp32 ran on one input only: user turns, one vector. On all turns, best chunk won, and fp32 with
best chunk was skipped for its running time (about 5 hours projected on this machine), so there is no fp32 figure for all turns.
On user turns, one vector was picked over best chunk by a single question (459 against 458 of 470), and fp32 with best chunk was
not measured. The "on par" statement above rests on int8 rows only.

## Our results

Each question searches only its own sessions (about 48). **any-hit@k**: at least one of the question's sessions is among the first
k. **strict@k**: all of them are.

<!-- tables -->
**470 answerable questions** (share, count, 95% Wilson interval in percent)

| Configuration | any-hit@5 | any-hit@10 | strict@5 | strict@10 |
|---|---|---|---|---|
| BM25, all turns, one document per session | 97.0% (456/470; 95.1-98.2) | 98.1% (461/470; 96.4-99.0) | 83.0% (390/470; 79.3-86.1) | 90.2% (424/470; 87.2-92.6) |
| bge-m3 int8, user turns, one vector | 97.7% (459/470; 95.9-98.7) | 99.4% (467/470; 98.1-99.8) | 88.5% (416/470; 85.3-91.1) | 97.4% (458/470; 95.6-98.5) |
| bge-m3 int8, user turns, best chunk | 97.4% (458/470; 95.6-98.5) | 99.4% (467/470; 98.1-99.8) | 87.7% (412/470; 84.4-90.3) | 97.2% (457/470; 95.3-98.4) |
| bge-m3 int8, all turns, one vector | 94.5% (444/470; 92.0-96.2) | 97.4% (458/470; 95.6-98.5) | 82.6% (388/470; 78.9-85.7) | 91.7% (431/470; 88.9-93.9) |
| bge-m3 int8, all turns, best chunk | 97.4% (458/470; 95.6-98.5) | 99.1% (466/470; 97.8-99.7) | 89.6% (421/470; 86.5-92.0) | 96.4% (453/470; 94.3-97.7) |
| bge-m3 fp32, user turns, one vector | 97.4% (458/470; 95.6-98.5) | 99.6% (468/470; 98.5-99.9) | 89.6% (421/470; 86.5-92.0) | 98.1% (461/470; 96.4-99.0) |

**All 500 questions** (the 30 `_abs` ones scored against their listed sessions, as MemPalace does)

| Configuration | any-hit@5 | any-hit@10 |
|---|---|---|
| BM25, all turns, one document per session | 97.0% (485/500; 95.1-98.2) | 98.2% (491/500; 96.6-99.1) |
| bge-m3 int8, user turns, one vector | 97.8% (489/500; 96.1-98.8) | 99.4% (497/500; 98.3-99.8) |
| bge-m3 int8, user turns, best chunk | 97.6% (488/500; 95.9-98.6) | 99.4% (497/500; 98.3-99.8) |
| bge-m3 int8, all turns, one vector | 93.8% (469/500; 91.3-95.6) | 97.2% (486/500; 95.4-98.3) |
| bge-m3 int8, all turns, best chunk | 97.4% (487/500; 95.6-98.5) | 99.2% (496/500; 98.0-99.7) |
| bge-m3 fp32, user turns, one vector | 97.6% (488/500; 95.9-98.6) | 99.6% (498/500; 98.6-99.9) |
<!-- /tables -->

## Published figures

Read at their sources on 2026-12-21. **None of these systems was run here**, and each row has its own definition, input text and
code, so these are not one comparison.

| System | Figure | What it measures | Source |
|---|---|---|---|
| agentmemory 0.9.31, BM25 component | any-hit@5 96.2% (452/470), strict@5 84.7% (398/470) | 470 answerable; all turns with role tags and session date; Porter stemming, stop words, synonyms | [2026-10-28 evaluation](https://github.com/rohitg00/agentmemory/blob/1432d20f65b7fda0bb07beec444be77e2fa44fdc/docs/benchmarks/2026-10-28-retrieval-evaluation.md) |
| agentmemory 0.9.37 candidate | strict@5 87.0% (409/470) | 470 answerable, all required sessions in the top 5 | [2026-12-15 retrieval](https://github.com/rohitg00/agentmemory/blob/1432d20f65b7fda0bb07beec444be77e2fa44fdc/docs/benchmarks/2026-12-15-retrieval.md) |
| agentmemory, historical BM25 + vectors (all-MiniLM-L6-v2) | any-hit@5 95.2%, any-hit@10 98.6% | any-hit; an older input pipeline | [LongMemEval report](https://github.com/rohitg00/agentmemory/blob/1432d20f65b7fda0bb07beec444be77e2fa44fdc/benchmark/LONGMEMEVAL.md) |
| MemPalace raw (ChromaDB, all-MiniLM-L6-v2) | R@5 96.6%, R@10 98.2% | any-hit over all 500; user turns only, one document per session | [benchmarks](https://github.com/MemPalace/mempalace/blob/cf4cbcad042e71bc20333d6afe71ee164ae92ef6/benchmarks/README.md), [script](https://github.com/MemPalace/mempalace/blob/cf4cbcad042e71bc20333d6afe71ee164ae92ef6/benchmarks/longmemeval_bench.py) |

**The 30 unanswerable questions** (id ending in `_abs`) still list sessions in the data set. MemPalace's script has no special case
for them: it scores all 500 against `answer_session_ids`. agentmemory leaves them out of its retrieval figures. Our main table
leaves them out; the second one counts them as MemPalace does.

**Harness check.** Our BM25 row is within 3 points of agentmemory's BM25 component (any-hit@5 97.0% against 96.2%, strict@5 83.0%
against 84.7%). The two differ in tokenizer, stemming and dates, so they need not agree exactly.

## Method

- **Data:** `longmemeval_s_cleaned.json` from [xiaowu0162/longmemeval-cleaned](https://huggingface.co/datasets/xiaowu0162/longmemeval-cleaned),
  revision `98d7416c24c778c2fee6e6f3006e7a073259d48f`, sha256 `d6f21ea9d60a0d56f34a05b609c79c88a451d2ae03597821ea3d5a9678c3a442`. Not in
  this repository.
- **Documents:** the turns of one session joined by newlines, without dates or role tags. "User turns" keeps only the user's.
- **One vector:** Cogscribe's embedder cuts the text at 512 tokens, so the rest of a long session is not seen.
- **Best chunk:** pieces of up to 500 tokens (whole words, no overlap); the session scores as its best piece. The size was fixed
  before the first scored run and not tuned.
- **BM25:** Okapi, k1 = 1.2, b = 0.75, lowercased runs of letters and digits; no stemming, no stop words.
- A session id listed twice in one question counts once, at its best score.
- **fp32:** run only for the better int8 row of each input, judged by any-hit@5 (470 questions). For user turns that is one
  vector (97.7% against 97.4% for best chunk; strict@5 agrees). For all turns it is best chunk, so fp32 was not run there.
- **Vectors:** `cogscribe.embed`, CPU, 8 threads. int8 embeds every text alone; fp32 in batches of 32.

## Run it

```bash
uv run python bench/longmemeval/run.py tables     # rebuild the tables from results/, no data set or model needed
uv run python bench/longmemeval/run.py selftest   # the metrics on made-up cases
# measure again: results/<name>.json is rewritten; vectors are cached, so a stopped run continues
uv run python bench/longmemeval/run.py run bm25 int8-user-one int8-user-chunks int8-all-one int8-all-chunks \
  --data longmemeval_s_cleaned.json --cache vectors.sqlite
# fp32 needs its own process: one embedding model per process
uv run python bench/longmemeval/run.py run fp32-user-one --data longmemeval_s_cleaned.json --cache vectors.sqlite
```

`results/<configuration>.json` holds, per question, its id, type and the rank of each of its sessions; no session text.

## Limits

- Retrieval only: whether an answer comes out right is not measured.
- Public chat data in English. Cogscribe's notes are short curated files, often in two languages.
- No paired test between configurations is computed; the intervals are per row.

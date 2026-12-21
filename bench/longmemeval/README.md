# LongMemEval-S: does bge-m3 find the right session?

**bge-m3 on raw sessions, not engram's shipped path.** engram embeds the name, description and first 500 body characters of
curated notes and then filters the hits. This test says nothing about either. No language model is called.

RESULT_PLACEHOLDER

## Our results

Each question searches only its own sessions (about 48). **any-hit@k**: at least one of the question's sessions is among the first
k. **strict@k**: all of them are.

<!-- tables -->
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
- **One vector:** engram's embedder cuts the text at 512 tokens, so the rest of a long session is not seen.
- **Best chunk:** pieces of up to 500 tokens (whole words, no overlap); the session scores as its best piece. The size was fixed
  before the first scored run and not tuned.
- **BM25:** Okapi, k1 = 1.2, b = 0.75, lowercased runs of letters and digits; no stemming, no stop words.
- A session id listed twice in one question counts once, at its best score.
- **Vectors:** `engram.embed`, CPU, 8 threads. int8 embeds every text alone; fp32 in batches of 32.

## Run it

```bash
uv run python bench/longmemeval/run.py tables     # rebuild the tables from results/, no data set or model needed
uv run python bench/longmemeval/run.py selftest   # the metrics on made-up cases
# measure again: results/<name>.json is rewritten; vectors are cached, so a stopped run continues
uv run python bench/longmemeval/run.py run bm25 int8-user-one int8-user-chunks int8-all-one int8-all-chunks \
  --data longmemeval_s_cleaned.json --cache vectors.sqlite
```

`results/<configuration>.json` holds, per question, its id, type and the rank of each of its sessions; no session text.

## Limits

- Retrieval only: whether an answer comes out right is not measured.
- Public chat data in English. engram's notes are short curated files, often in two languages.
- No paired test between configurations is computed; the intervals are per row.

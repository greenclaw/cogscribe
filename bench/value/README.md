# Does Cogscribe make Claude Code better?

Cogscribe adds two things to Claude Code's built-in memory: a curator that saves decisions Claude left out, and recall, which shows Claude
the notes that fit a prompt. We measured how many decisions get saved, how often the embedding model behind recall finds the right past
chat, and how many coding tasks succeed. The curator saved every decision Claude had missed in our 20 short sessions; whether recall makes
coding tasks succeed more often is still open, and we have not yet run another memory tool beside Cogscribe.

Cogscribe was called engram until 2026-12-21, and the result files, measured versions and commands keep that name. The sessions and coding
tasks ran on 2026-12-20 with Claude Code 2.1.353 and the model claude-sonnet-5-5.

## Keeping decisions: the curator saved what Claude had missed

20 short sessions, each ending with an explicit decision, run once in each kind of project. For every decision Claude had not saved, the
curator read the session, and a fresh session then tried the task that needs it.

| Project | Saved by Claude Code itself | Of the rest, saved by the curator | Of these, the fresh session passed |
|---|---|---|---|
| without notes | 9 of 20 (26% to 66%) | **11 of 11** (74% to 100%) | 9 of 11 (52% to 95%) |
| with 120 notes | 13 of 20 (43% to 82%) | **7 of 7** (65% to 100%) | 5 of 7 (36% to 92%) |

The brackets are 95% intervals: the range where the true share plausibly lies, wide as the sessions are few. Both rows use the same
sessions, so do not add them up. The curator ran right after the session; as shipped it starts later, so notes usually help from the session
after next.

## Search: the embedding model is close to published figures in all but one setup

LongMemEval-S asks 500 questions about past chats, each with about 48 sessions to search. This tests the embedding model on raw
conversations, not Cogscribe's whole path, which searches short curated notes and then filters the hits. The table covers the 470 questions
that have an answer. **Any-hit@5** means at least one right session is among the first five results; **strict@5** means all of them are.

| Our runs | Any-hit@5 | Strict@5 |
|---|---|---|
| plain word search (BM25), all turns | 97.0% (95.1 to 98.2) | 83.0% (79.3 to 86.1) |
| small model (int8), user turns, one vector per session | 97.7% (95.9 to 98.7) | 88.5% (85.3 to 91.1) |
| small model, user turns, best chunk of a session | 97.4% (95.6 to 98.5) | 87.7% (84.4 to 90.3) |
| small model, all turns, one vector per session | 94.5% (92.0 to 96.2) | 82.6% (78.9 to 85.7) |
| small model, all turns, best chunk of a session | 97.4% (95.6 to 98.5) | 89.6% (86.5 to 92.0) |
| large model (fp32), user turns, one vector per session | 97.4% (95.6 to 98.5) | 89.6% (86.5 to 92.0) |

- Plain word search is close on the easy measure, any-hit. On strict the model scores higher in four of its five rows.
- With one vector per session over all turns, the model does worse than plain word search: it reads only the start of a long session.
- The small model, which a new user gets, does about as well as the large one on the one input where both ran.

Other tools publish these figures. We did not run them, and their input and definitions differ, so this is no ranking.

| Published by | Figure | What it counts |
|---|---|---|
| [agentmemory 0.9.31](https://github.com/rohitg00/agentmemory/blob/1432d20f65b7fda0bb07beec444be77e2fa44fdc/docs/benchmarks/2026-10-28-retrieval-evaluation.md), word search part | any-hit@5 96.2%, strict@5 84.7% | 470 questions, all turns |
| [agentmemory 0.9.37 candidate](https://github.com/rohitg00/agentmemory/blob/1432d20f65b7fda0bb07beec444be77e2fa44fdc/docs/benchmarks/2026-12-15-retrieval.md) | strict@5 87.0% | 470 questions |
| [agentmemory, older version](https://github.com/rohitg00/agentmemory/blob/1432d20f65b7fda0bb07beec444be77e2fa44fdc/benchmark/LONGMEMEVAL.md), words and vectors | any-hit@5 95.2% | an older way of preparing the text |
| [MemPalace, raw mode](https://github.com/MemPalace/mempalace/blob/cf4cbcad042e71bc20333d6afe71ee164ae92ef6/benchmarks/README.md) | any-hit@5 96.6% | all 500 questions, user turns only |

Read on 2026-12-21. Over all 500 questions, as MemPalace counts, our model rows reach 93.8% to 97.8% any-hit@5; the 97.8% is the setup
closest to its own, user turns with one vector per session. Method: [bench/longmemeval](../longmemeval/README.md).

## Coding tasks: more passed with Cogscribe, but it may be chance

24 tasks that need an earlier decision, two runs each, in a project with 405 notes whose index Claude Code loads only in part. **26 of 48
runs passed with Cogscribe and 19 of 48 with built-in memory alone.** That is 15 points more (99% interval from -2 to +35 points); as zero
lies inside, it may be chance.

The only public run of other tools on coding tasks that we know is
[agent-memory-bench](https://github.com/GiulioDER/agent-memory-bench/blob/f460123bf7cc951bf09af8ccb37135d365c42211/docs/STATUS.md) (read on
2026-12-21). It used another model (deepseek-v4-flash) and another baseline (a curated CLAUDE.md file), so its figures are not comparable:

| Tool | Change against that run's baseline | 95% interval |
|---|---|---|
| MemPalace | +2.8 points | -2.0 to +8.6 |
| Claude Mem | +4.4 points | -2.9 to +11.9 |

The benchmark covers more tools, some in runs added later. None was reliably better than the baseline, and one was reliably worse. Its
authors also make `recall`, one of the tools it tests.

**What it costs.** On these tasks we saw no saving. With Cogscribe a run read about 138,000 tokens and made 4.6 tool calls, against 134,000
and 4.1 without. One curator run on a session with a missed decision read about 118,000 tokens without notes and 138,000 with 120. Most of
these tokens came from the prompt cache. Every finished session costs a curator run, even with nothing to save (not measured).

## What this does not show

- **A gain from recall in small projects.** We measured none. In the 405-note project, 18 of 24 runs passed with and without Cogscribe when the
  needed note was in the part of the index that Claude Code loads.
- **Long sessions, or facts said in passing.** Every decision here was explicit and closed a short session.
- **That it does no harm.** On 8 tasks that need no memory, 7 passed with and without it. On the 24 above, a note it showed caused one failure.
- **Daily use.** The tasks and notes are invented, and we chose to put half of the needed notes beyond the loaded index.

Rules, choice of tasks, all limits and how to run it again: [METHOD.md](METHOD.md).

## A benchmark by others

In one pass of 40 questions of [CL-Bench 1.0](https://github.com/pgasawa/continual-learning-bench), Cogscribe's curator changed notes after 2 of them and after none past the schema change, because the benchmark tells Claude to keep notes itself. No other tool was run on it beyond a check of 3 questions. The method and the rows are in [bench/clbench](../clbench/README.md). A comparison with other tools needs tasks in which Claude is not told to save.

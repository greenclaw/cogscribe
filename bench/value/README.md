# Does engram make Claude Code better?

This benchmark runs Claude Code on small coding jobs whose right answer depends on something learned in an earlier
session, and compares three conditions with the same model, prompts and repository state:

| | Built-in memory | engram |
|---|---|---|
| C0 | off | off |
| C1 | on, as shipped | off |
| C2 | on, as shipped | on: prompt hook, Stop hook, write guard |

C1 is the baseline that counts. C0 only shows how large the problem is. Every job is graded by a script on inputs the
agent never sees; no language model judges anything.

**State: pilot only.** `results/pilot-a.md` holds 20 runs on 4 tasks. They show that the harness works; they are not a result.
No scored run exists yet, so there is nothing to quote.

## What is measured

- **Part A, use of memory.** The store is given, the same files in C1 and C2. Size S has about 120 notes and an index that
  Claude Code loads whole. Size L has about 400 notes; Claude Code loads only the first 200 lines or 25 KB of the index,
  and half of the needed notes are listed beyond that cut.
- **Part B, the whole loop.** The fact comes up in an earlier session, each condition saves what it saves by itself (C2
  also runs `engram curate auto`), then a fresh session gets the job. The store starts with the S notes without the needed
  one. The curator runs with `ENGRAM_AUTO_IDLE_S=0`; with the default it would skip a session that has just ended.
- **Harm.** Eight jobs that need no memory.

Per run: pass or fail, tool calls (all, and before the first edit by the Edit or Write tool), tokens by kind, wall time,
whether the needed note was in context and by which way. A run counts only if its transcript proves its condition: engram's
hook output in C2, none in C0 and C1. API errors and usage limits are void runs, repeated and counted; a timeout is a failure.

## The verdict rule, fixed before the first scored run

The smallest effect of interest is 15 points of success, C2 against C1. With the 95% bootstrap interval over tasks:
above 0 is "better", inside -15 to +15 is "no meaningful difference", below 0 is "worse", anything else is "cannot tell".
The word is never printed without its interval.

## Where the tasks come from

29 tasks come from [agent-memory-bench](https://github.com/GiulioDER/agent-memory-bench) (Apache-2.0, see `NOTICE.md`).
Six are ours, on a copy of [cachetools](https://github.com/tkem/cachetools) (MIT).

Read this before you trust any number here: **in that benchmark's own official run these tasks did not separate memory tools.**
No arm's 95% interval excluded zero, and the arm with meaningless filler text scored highest (0.672, against 0.659 without
memory). That run used another model (deepseek-v4-flash), one seed per cell and 26 tasks. We pick the tasks a model
without memory mostly fails, and screen each one again on the model under test.

All companies, people, incidents and decisions in the tasks and notes are invented.

## Run it

Needs Docker, Python 3.11+, `uv`, and the embedding model in the Hugging Face cache (`BAAI/bge-m3`).

```bash
python bench/value/run.py build                                   # image for the current commit
python bench/value/run.py check                                   # every task: naive fails, informed passes
python bench/value/selftest.py                                    # admission and verdict logic
python bench/value/run.py run bench/value/plans/pilot.json --out /path/outside/the/repo --stub    # no model, no credential
CLAUDE_CODE_OAUTH_TOKEN=... python bench/value/run.py run bench/value/plans/pilot.json --out /path/outside/the/repo
python bench/value/analyze.py /path/outside/the/repo/results.jsonl
```

The runner resumes: it skips every run that already has a counted result. Each run gets a new container, home directory and
copy of the project. The agent's container reaches `api.anthropic.com` through a proxy and nothing else; the checker runs
afterwards in a container without network. The credential is passed by name, and every output is scanned for it.

## Limits

- The reused projects hold 2 to 6 files, so a note can save few exploration calls there.
- The distractor notes were written by a model (Claude Sonnet) on request; 40 of them are close in topic to a needed note
  and say something different, ten of those outdated. The needed notes are what Claude itself saved in the earlier sessions; where it saved nothing, the session was repeated
  with a request to save the decision (two of the four pilot tasks).
- The author of the tasks works on engram's side. The tasks and checks are frozen in a commit before the first scored run.
- Whether a fact was "stored" in part B is a pattern match on the notes, not a judgement.
- The model's prompt cache is shared between runs, so the split between cache reads and writes depends on the order of runs.
- Wall time depends on the machine; its load is recorded with every run.

A change to recall ranking, hook output, the embedder or the curator needs a new run.

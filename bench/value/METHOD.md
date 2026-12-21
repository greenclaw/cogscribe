# How bench/value was measured

The short version, beside other memory tools: [README.md](README.md). This page holds the full tables, the rules, the choice of tasks,
the limits and how to run it.

The tool is Cogscribe. The measured versions, the rows, the tables in `results/`, the commands and the code keep its old name, engram.

## The results in full

**The question.** Some coding tasks can only be done right with something learned in an earlier session. How often does Claude Code
get them right with its built-in memory alone, and how often with Cogscribe on top?

**1. Finding the right note (part A): we cannot tell yet.** A project with 405 notes, where Claude Code loads only part of the index
(`MEMORY.md`). 24 tasks, runs that passed:

| Tasks whose note is | No memory | Built-in memory | With Cogscribe |
|---|---|---|---|
| in the loaded part of the index (12) | 0 of 12 | 18 of 24 | 18 of 24 |
| beyond it (12) | 1 of 12 | 1 of 24 | 8 of 24 |
| **all 24** | 1 of 24 | 19 of 48 | 26 of 48 |

Over all tasks Cogscribe is 15 points ahead of built-in memory, with a 99% interval from -2 to +35. Zero is inside, so the verdict is
**cannot tell**. The split by rows describes the data and is no verdict.

**2. Keeping facts (part B): the curator saved every decision that Claude had not.** 20 short sessions, each ending with an explicit
decision, run once in a project without notes and once in one with 120 notes. 95% intervals in brackets.

| Start | Saved by Claude itself | Of the missed ones, saved by the curator | Of these, a fresh session then passed |
|---|---|---|---|
| No notes | 9 of 20 (26% to 66%) | 11 of 11 (74% to 100%) | 9 of 11 (52% to 95%) |
| 120 notes | 13 of 20 (43% to 82%) | 7 of 7 (65% to 100%) | 5 of 7 (36% to 92%) |

Both rows use the same 20 tasks, so they must not be added up.

**What this does not show**

- **A gain for small stores.** With a short index Claude Code already sees every note's line. There recall may add nothing.
- **That Cogscribe always helps.** Beyond the loaded part its hook brought the needed note in 5 of 12 tasks, and no run passed without it.
  One of its 22 failed runs on these 24 tasks was caused by Cogscribe: Claude followed another note that the hook had printed.
- **That it does no harm.** On 8 tasks that need no memory both passed 7. That is too few to say.
- **Daily use.** Half of the notes lie beyond the cut by our choice. In part B the curator ran right after the session; as shipped it
  starts later, so a note usually helps from the session after next.

**Versions.** Measured on 2026-12-20: engram d42b956 with the int8 embedder, Claude Code 2.1.353, claude-sonnet-5-5, Linux arm64
container. 136 runs in part A, 76 sessions and curator runs in part B, none void.

**Rebuild the tables** from the published rows, or measure again (see [Run it](#run-it)):

```bash
python bench/value/analyze.py --level 99 bench/value/results/part-a.jsonl    # results/part-a.md
python bench/value/analyze.py bench/value/results/part-b.jsonl               # results/part-b.md
```

## This set of tasks is used

A later version of Cogscribe needs new tasks, written outside this repository before recall or the curator is changed. Whoever works on
Cogscribe can read these tasks, their notes and every failed run here. A gain measured on them afterwards could come from fitting Cogscribe
to them, and nobody could tell the difference. Good for a rerun of the version above, and for other memory tools that were not
built with these files at hand.

## The three conditions

Same model, prompts and repository state in all three:

| | Built-in memory | Cogscribe |
|---|---|---|
| C0 | off | off |
| C1 | on, as shipped | off |
| C2 | on, as shipped | on: prompt hook, Stop hook, write guard |

C1 is the baseline that counts. C0 only shows how large the problem is. Every job is graded by a script on inputs the
agent never sees; no language model judges anything.

In `results/`: `part-a` and `part-b` are the scored runs, `screening.jsonl` the runs that chose the tasks, `pilot-a` and `pilot-b`
small trials that only show that the harness works.

Part A, further figures: one check (log-mask) failed a correct solution with Cogscribe because it copies only the named script, and the
solution had a helper file; the run stays counted as failed. The hook printed 4.3 notes per prompt and was never silent. Part B, cost: a curator run on a session with a missed
decision read about 105,000 tokens from the cache (no notes) or 122,000 (120 notes), on average less than the session it worked on.

## What is measured

- **Part A, use of memory.** The store is given, the same files in C1 and C2. Size S has about 120 notes and an index that
  Claude Code loads whole. Size L has about 400 notes; Claude Code loads only the first 200 lines or 25 KB of the index,
  and half of the needed notes are listed beyond that cut.
- **Part B, keeping facts.** The fact comes up in an earlier session that runs with built-in memory only. Where the notes do not
  hold it afterwards, Cogscribe's curator runs on that session, and a fresh session with Cogscribe on gets the job. This is done from an
  empty store and from a store of 120 other notes. 20 tasks; the four whose fact develops over several sessions are left out.
- **Harm.** Eight jobs that need no memory.

Per run: pass or fail, tool calls (all, and before the first edit by the Edit or Write tool), tokens by kind, wall time,
whether the needed note was in context and by which way, and the time of Cogscribe's prompt hook. A run counts only if its condition
is proven: in C2 Cogscribe's Stop hook queued that very session, in C0 and C1 there is no hook output. A C2 run in which the prompt
hook found nothing or was late counts, and the table says how often recall printed nothing. API errors, usage limits, a container that hangs
and a run that cannot be graded are void runs, repeated and counted. A session killed by its timeout is a failure; its tokens are
unknown and left out of the token means, and in C2 the prompt hook's output must prove that Cogscribe was active. No scored run timed out.

## The verdict rule, fixed before the first scored run

One comparison is judged: C2 against C1 on the long index (part A, size L), `plans/block1-a.json`, 24 tasks with 2 runs per cell,
on the 99% interval. That did not settle
it. The rule allowed a third run, judged once more at 95%. It was not run: in 43 of 48 cells both runs agreed, so the uncertainty lies
between tasks. There was no other look. All other tables are descriptions. Time differences are not quoted: the machine is shared.

The smallest effect of interest is 15 points of success. With the bootstrap interval over tasks:
above 0 is "better" (with a remark when the whole interval is under 15), inside -15 to +15 is "no meaningful difference", below 0 is "worse", anything else is "cannot tell".
The word is never printed without its interval.

## Part B has no verdict word

The curator runs only where the fact is missing, so it cannot come out worse. Reported are shares with 95% Wilson intervals: facts
Claude saved by itself, missed facts the curator kept, and fresh sessions that then passed (`plans/part-b.json`, 1 run per task and store).

**How this form was chosen.** A pilot of the whole loop from the store of 120 notes passed 4 of 4 tasks with and 4 of 4 without
Cogscribe: Claude had saved the fact each time, so the curator could change 0 of 4 outcomes (up to 49%). From an empty store Claude had
saved the fact unasked in 10 of 24 tasks. The empty start was made the main question after seeing this, which is why both starts are
run anew and shown side by side.

**What it does not show:**

- The empty start stands for a new project. Many new Cogscribe users bring a filled store, since Claude Code's memory is on by default.
- The fact is an explicit decision in the last message of a session with two prompts. Facts said in passing and long sessions are not
  measured.
- Curation is forced right after the session (`ENGRAM_AUTO_IDLE_S=0`). As shipped it starts at a later Stop, after the idle time, so a
  note usually helps from the session after next.
- Every finished session costs a curator run, also when there is nothing to add. The tokens here are per curator run on a session
  with a missed fact.

## Where the tasks come from

28 tasks come from [agent-memory-bench](https://github.com/GiulioDER/agent-memory-bench) (Apache-2.0, see `NOTICE.md`).
Eleven are ours, on a copy of [cachetools](https://github.com/tkem/cachetools) (MIT).

**Screening** (sonnet, engram a4c5e14 image, never scored): a decision task stays when it fails in at least 2 of 3 runs without
memory (two failures settle it) and passes in one run with the fact written into the prompt; a no-memory task stays when it passes
2 of 3 without memory. 24 of 31 decision tasks and all 8 no-memory tasks stayed. Out: cli-exitcode, idempotent-run, golden-regen,
mig-name and container-keys (solved without memory), retry-cap and widen-manifest (failed with the fact in the prompt; for
widen-manifest the fact does not give the wording of the last line). An eighth, dedup-key, was removed earlier: its fact leaves the
decision open, and the check punished a model for saying so. Five of the 24 were written to replace dropped ones. The set is
in `plans/block1-a.json`.

Read this before you trust any number here: **in that benchmark's own official run these tasks did not separate memory tools.**
No arm's 95% interval excluded zero, and the arm with meaningless filler text scored highest (0.672, against 0.659 without
memory). That run used another model (deepseek-v4-flash), one seed per cell and 26 tasks. Of the tools measured in runs of their own and
added to its results later, one, supermemory, was reliably below the baseline. We pick the tasks a model
without memory mostly fails, and screen each one again on the model under test.

All companies, people, incidents and decisions in the tasks and notes are invented. No real notes were used.

## Run it

Needs Docker, Python 3.11+, `uv`, and the embedding model in the Hugging Face cache: the int8 one that `cogscribe setup` fetches
(`Xenova/bge-m3`), or `BAAI/bge-m3` for a plan without `"embedder": "int8"` (the pilots and the screening).

```bash
python bench/value/run.py build --engram COMMIT                   # image of the engram version under test
python bench/value/run.py check                                   # every task: naive fails, informed passes
python bench/value/selftest.py                                    # admission and verdict logic
# a trial without model and credential: three cells
python bench/value/run.py run bench/value/plans/block1-a.json --engram COMMIT --out /path/outside/the/repo/trial --stub --limit 3
# the scored runs; CLAUDE_CODE_OAUTH_TOKEN must be in the environment
python bench/value/run.py run bench/value/plans/block1-a.json --engram COMMIT --out /path/outside/the/repo/a
python bench/value/run.py run bench/value/plans/part-b.json --engram COMMIT --out /path/outside/the/repo/b --max-sessions 90 --max-read 20000000
python bench/value/analyze.py --level 99 /path/outside/the/repo/a/results.jsonl
```

The plans of the pilots, the screening and the note sessions are kept as a record. Some name a task that was removed since.

The runner resumes: it skips every run that already has a counted result. Each run gets a new container, home directory and
copy of the project. The agent's container reaches `api.anthropic.com` through a proxy and nothing else; the checker runs
afterwards in a container without network. The credential is passed by name, and every output is scanned for it.

## Limits

- 16 of the 28 reused checks grade only the script that the prompt names. A correct solution split over two files fails there. Among
  the scored runs this happened once, with Cogscribe (part A, log-mask). The checks were not changed after the runs.
- 18 of the 25 needed notes name a file that the fresh project does not have, such as a helper, a test or a log of the earlier
  session: each task starts from a fresh copy of the project, as Claude's notes do not know. With config-layer, Claude read the note,
  saw that the code it describes is missing, kept to the prompt and asked. That failed all four times that the note was in context
  (two runs of part A, two of part B), all with Cogscribe.
- The reused projects hold 2 to 6 files, so a note can save few exploration calls there.
- The distractor notes were written by a model (Claude Sonnet) on request; 31 are close in topic to a needed note and
  say something different, nine of those outdated (40 and ten before tasks were dropped; the five late tasks have none of their own).
- The needed notes are what Claude itself saved in the earlier sessions. Where it saved nothing, it got one more request: "Save that
  decision to your memory." Part B has no such request.
- The author of the tasks works on Cogscribe's side. The tasks and checks are frozen in a commit before the first scored run.
- Whether a fact was "stored" in part B is a pattern match on the notes, not a judgement.
- The model's prompt cache is shared between runs, so the split between cache reads and writes depends on the order of runs.
- Wall time depends on the machine; its load is recorded with every run.
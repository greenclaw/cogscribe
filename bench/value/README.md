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

**State: frozen, no scored run yet, so there is nothing to quote.** `results/pilot-a.md` (20 runs, 4 tasks) and
`results/pilot-b.md` (8 runs, 4 tasks) show that the harness works. `results/screening.jsonl` holds the runs that chose the tasks.

**What a result here can and cannot say.** The scored comparison covers two places where engram can help: an index that is cut
(size L), and facts that may never have been saved (part B). With a small store and a short index Claude Code already sees every
note's line, and engram may gain nothing there. This belongs next to every number quoted from here.

## What is measured

- **Part A, use of memory.** The store is given, the same files in C1 and C2. Size S has about 120 notes and an index that
  Claude Code loads whole. Size L has about 400 notes; Claude Code loads only the first 200 lines or 25 KB of the index,
  and half of the needed notes are listed beyond that cut.
- **Part B, keeping facts.** The fact comes up in an earlier session that runs with built-in memory only. Where the notes do not
  hold it afterwards, engram's curator runs on that session, and a fresh session with engram on gets the job. This is done from an
  empty store and from a store of 120 other notes. 20 tasks; the four whose fact develops over several sessions are left out.
- **Harm.** Eight jobs that need no memory.

Per run: pass or fail, tool calls (all, and before the first edit by the Edit or Write tool), tokens by kind, wall time,
whether the needed note was in context and by which way, and the time of engram's prompt hook. A run counts only if its condition
is proven: in C2 engram's Stop hook queued that very session, in C0 and C1 there is no hook output. A C2 run in which the prompt
hook found nothing or was late counts, and the table says how often recall printed nothing. API errors and usage limits are void runs, repeated and counted; a timeout is a failure.

## The verdict rule, fixed before the first scored run

One comparison is judged: C2 against C1 on the long index (part A, size L), `plans/block1-a.json`, 24 tasks with 2 runs per cell,
on the 99% interval. If that does not settle it, a third run may follow, judged once more at 95%. There is no other look. All other
tables are descriptions. Time differences are not quoted: the machine is shared.

The smallest effect of interest is 15 points of success. With the bootstrap interval over tasks:
above 0 is "better" (with a remark when the whole interval is under 15), inside -15 to +15 is "no meaningful difference", below 0 is "worse", anything else is "cannot tell".
The word is never printed without its interval.

## Part B has no verdict word

The curator runs only where the fact is missing, so it cannot come out worse. Reported are shares with 95% Wilson intervals: facts
Claude saved by itself, missed facts the curator kept, and fresh sessions that then passed (`plans/part-b.json`, 1 run per task and store).

**How this form was chosen.** A pilot of the whole loop from the store of 120 notes passed 4 of 4 tasks with and 4 of 4 without
engram: Claude had saved the fact each time, so the curator could change 0 of 4 outcomes (up to 49%). From an empty store Claude had
saved the fact unasked in 10 of 24 tasks. The empty start was made the main question after seeing this, which is why both starts are
run anew and shown side by side.

**What it does not show:**

- The empty start stands for a new project. Many new engram users bring a filled store, since Claude Code's memory is on by default.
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
memory). That run used another model (deepseek-v4-flash), one seed per cell and 26 tasks. We pick the tasks a model
without memory mostly fails, and screen each one again on the model under test.

All companies, people, incidents and decisions in the tasks and notes are invented.

## Run it

Needs Docker, Python 3.11+, `uv`, and the embedding model in the Hugging Face cache: the int8 one that `engram setup` fetches
(`Xenova/bge-m3`), or `BAAI/bge-m3` for a plan without `"embedder": "int8"` (the pilots and the screening).

```bash
python bench/value/run.py build --engram COMMIT                   # image of the engram version under test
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
- The distractor notes were written by a model (Claude Sonnet) on request; 31 are close in topic to a needed note and
  say something different, nine of those outdated (40 and ten before tasks were dropped; the five late tasks have none of their own).
- The needed notes are what Claude itself saved in the earlier sessions. Where it saved nothing, it got one more request: "Save that
  decision to your memory." Part B has no such request.
- The author of the tasks works on engram's side. The tasks and checks are frozen in a commit before the first scored run.
- Whether a fact was "stored" in part B is a pattern match on the notes, not a judgement.
- The model's prompt cache is shared between runs, so the split between cache reads and writes depends on the order of runs.
- Wall time depends on the machine; its load is recorded with every run.

A change to recall ranking, hook output, the embedder or the curator needs a new run.

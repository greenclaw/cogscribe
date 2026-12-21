# Does engram help Claude Code learn a database?

engram is Cogscribe, called engram until 2026-12-21. The measured version, the rows and this code keep the old name.

**On this benchmark engram had almost nothing to add**, because each of its prompts tells Claude to keep its own notes, and Claude did.
In one pass over all 40 questions of `database_exploration` (2026-12-22, claude-sonnet-5-5 at effort `low`, curation right after each
question) the curator changed something after 2 of the 20 questions before the schema change (3 note updates and 2 index lines) and after
none of the 20 that follow. engram's hook showed no note that the memory index did not already list. Mean reward was 0.79 on questions
1-20 and 0.73 on questions 21-40. This is one pass with no baseline, so it says nothing on whether engram is better or worse. There was
one void attempt (the runner crashed after question 1 was graded, so its verdict turn and curation ran twice, and the first run's tokens
for them are not in the rows). Rows: [results/engram-pass-1.jsonl](results/engram-pass-1.jsonl). The other check of the harness, 3
questions in each arm with memory, is too small to compare the arms.

**The question.** Claude answers 40 questions about an unknown database, each in a fresh conversation. After question 20 the schema
changes, so earlier notes go stale. Does engram on top of Claude Code's built-in memory raise the score, above all after the change?
How does another memory tool, [claude-mem](https://github.com/thedotmack/claude-mem), do under the same conditions?

**The benchmark is not ours.** It is the task `database_exploration` of
[Continual Learning Bench 1.0](https://github.com/pgasawa/continual-learning-bench) (Apache-2.0, commit 5f8c50e). Its questions, databases,
order, prompts and grading run unchanged from its own code. A right answer scores 1 minus 1/15 for each exploratory query, a wrong one 0.
Its data must not end up in training sets, so no question, answer or database text is kept here.

## Arms

| Arm | What it has |
|---|---|
| builtin | Claude Code 2.1.353 with its built-in memory |
| engram | the same, plus engram a72ad58 installed as its plugin (int8 embedding model, all hooks, the curator) |
| claude-mem | the same, plus claude-mem 17.18.0 installed with `npx claude-mem install`, its defaults kept |
| stateless | no memory, a new container for each question (for a later run) |

Every arm uses claude-sonnet-5-5 at effort `low`, the benchmark's default. The memory directory stays between questions and the
conversation does not.

## One question

1. Claude gets the benchmark's prompt and explores with queries until it answers. Each query is one call of `claude -p`, as in the
   benchmark.
2. Before anybody knows the grade, the runner waits until claude-mem has nothing left to do, checks that the arm's tool worked, and saves
   the state. If something is wrong, the question is void and may be asked again.
3. The benchmark grades the answer. From here on this question is never asked again.
4. The same session gets the verdict in one extra turn, the same in every arm.
5. The tool does its own processing, and the runner waits for its end. engram's curator is started by the runner. claude-mem works beside
   the session. Its own queue and its record of running requests tell when it is done.

## Conditions that shape the result

- Each prompt of the benchmark tells Claude to read and update `MEMORY.md`. This helps built-in memory, which is the base of all arms.
- The benchmark announces the schema change in the prompt of question 21.
- engram curates right after each question. As shipped it starts at a later stop, half an hour after the session went quiet.
- engram's prompt hook sees the benchmark's prompt, which is mostly the same service text each time. Its output is recorded as it is.
- Because of the first point Claude writes most facts into its own notes before a tool gets to them. In the check with the real model
  engram's curator found nothing to add after any of its 3 questions, and engram's hook showed a note that the memory index lists anyway.

## What differs from the original benchmark

| Original | Here | Why |
|---|---|---|
| The verdict on question N opens the prompt of question N+1 | It goes to the session of question N, in an extra turn. The last verdict is delivered too | A tool that processes session N would otherwise see an ungraded answer |
| One conversation for all questions in the published Claude Code runs | A fresh one per question (`single_conversation=False`) | Otherwise the conversation itself is the memory |
| Another order in each run | The canonical order in every pass | Passes differ only by arm and chance |
| Claude Code 2.1.119, claude-sonnet-4-6 | 2.1.353, claude-sonnet-5-5 | Current versions |
| Open network, API key, root | Only api.anthropic.com, subscription token, a normal user | Safety |
| All tools | No WebSearch and no WebFetch | The search runs at the API, past the closed network, and the answers are public |
| A failed call is tried once more, then the whole run ends | Trouble at the API makes the question void, and it is asked again | A pass survives an outage |
| No readable answer twice, or none within 300 seconds, ends the whole run | Counted as a wrong answer (`failure` in the row) | Asking again would give Claude a second try at its own failure |

For these reasons no number from here belongs in one column with the published ones.

## What we do for claude-mem beyond its installation

- **Its worker is started with `claude-mem start` before the first session.** Claude Code hides the login token from hooks. A worker started
  by a hook therefore has no login, and stores nothing.
- **Its Stop hook is fired by the runner after each call.** It runs in the background, and `claude -p` ends before it gets anywhere.
  In an open session it runs. Without it claude-mem writes no session summaries.
- **Its search runtime and embedding model are fetched when the image is built**, since the closed container cannot fetch them at the first
  search. The build fails unless a search by meaning gave an answer, because claude-mem would otherwise fall back to keywords.
- **Its usage analytics and its automatic update are off.**

For engram the runner fires the Stop hook in one case only: after a call that ran out of time. Claude Code is killed there before it can
fire the hook, and without it Claude's own failure would void the question for engram and count as wrong in the other arms.

## What counts

A row counts only with all of this:

- no API error in the question or the verdict turn (a timeout counts as one, unless Claude was at work and the API gave no trouble). A
  verdict turn in which Claude itself ran out of time counts and is marked, because a second turn would be a second try at its notes
- the verdict stands in the question's own session
- the tool's processing ended within its limit (30 minutes) and without an error. A usage limit, a lost login, trouble at
  the API or a crash that stops claude-mem's observer voids the question, as a failure of engram's curator does
- proof that the arm is what it claims. For engram: its prompt hook ran, its Stop hook queued the session, and the curator finished it.
  For claude-mem: its context is in the session, it knows the session, and its observer made model calls for it. For the others: no
  output of any hook.

Inputs that claude-mem drops by its own rules (too old, buffer full, worker not reached in time, no usable reply of its observer in two
tries) do not void a row. They are its documented behaviour, like a prompt hook of engram that runs out of time. The table shows their
number, and the number of questions for which claude-mem stored no session summary. Its observer may decline to write one, so that
alone voids nothing.

An input that is cut because claude-mem's own request to shorten it met an error voids the question. One it cuts by its own rules is
counted with the drops.

When engram's prompt hook has no time to load its model or its index, it prints one line that says so and no notes. The row counts, the
line is not counted as text that the tool gave to Claude, and the table shows the number of such prompts.

Every other outcome is a void row with its reason, and it stays in the file. The row keeps what is known: the reward if the question was
graded, the tokens spent, the seconds. The table shows the tokens of void attempts apart from those of the counted questions. **A pass counts only when each of its questions has one
counted row.** A full pass also ends with a row that holds the benchmark's own score, and it must equal the mean of the
rows. The pass is the unit of the analysis, because its questions build on each other. Arms are compared by the 95% interval
(Welch) of the difference in mean reward per pass: "better", "worse" or "cannot tell".

**Resuming.** The same command goes on with an interrupted pass.

- Error before the grade, the wait and the check of the tool included: the container goes back to the state after the last question, and a
  fresh session gets the question again. Neither the model nor the runner has seen a grade, and the model has no trace of the first try.
- Error after the grade: the container goes back to the state right after the answer. Only the verdict turn and the processing are
  repeated, and the reward stays.
- claude-mem keeps its queue in memory only. That is why the runner waits for its end before it saves the state after the answer.
- Three failures in a row, a usage limit or a sign-in problem end the run.

## Isolation

The benchmark runs in a container without network. Claude runs in another one that holds nothing of the benchmark, and its only
neighbour is a proxy to api.anthropic.com. `clb.py isolate` looks from inside each arm's container for the benchmark's files, its canary
mark and its question texts, and tries to reach the outside. It fails too when api.anthropic.com cannot be reached, because then the proxy's
refusals would prove nothing. Claude can read the transcripts of its own earlier questions in the same
pass, as in the original.

The login token is passed by name with each call. It is in no image, file, log or command line, and every output is scanned for it.

## Run it

Needs Docker, Python 3.11+, `uv` and engram's int8 embedding model in the Hugging Face cache (`engram setup`). `DIR` and `OUT` must lie
outside the repository: `OUT` holds transcripts with questions and answers.

```bash
git clone https://github.com/pgasawa/continual-learning-bench DIR && git -C DIR checkout 5f8c50eb1e84b2eda2ef4faff757dfc812a0ea26
python bench/clbench/clb.py build   --clb DIR
python bench/clbench/clb.py setup   --clb DIR                 # fetches the two databases, 0.8 GB
python bench/clbench/clb.py isolate --clb DIR --out OUT
python bench/clbench/selftest.py
# a short pass without a model and a credential
python bench/clbench/clb.py run --clb DIR --out OUT --arm engram --pass 1 --questions 3 --stub
python bench/clbench/analyze.py --stub OUT/*/rows.jsonl
# a scored pass; CLAUDE_CODE_OAUTH_TOKEN must be in the environment
python bench/clbench/clb.py run --clb DIR --out OUT --arm engram --pass 1
```

`rows.jsonl` holds numbers, settings and fixed words only. A void reason names the kind of trouble; the full text, which can quote an answer
or a note, lies in `raw/` and `state/` of the pass. Each row also holds a digest of the harness's own files. A pass started with other
files is not continued, and passes with different digests do not go into one table.

## Limits

- The author works on engram's side. The rules above are fixed before the first scored run.
- claude-mem is judged as it runs under `claude -p` with the help listed above. Daily use in an open session may differ.
- The tokens of a call that ran out of time are not known, or appear under the verdict turn.
- The verdict turn's tokens are the session's total minus the question's, since Claude Code reports the total of a resumed session. In the
  9 real sessions this total was the sum of the transcript's requests, plus the subagent's where Claude had started one.
- After a resumed question, claude-mem's worker starts anew and its observer has lost its running conversation. Such rows are marked `restored`.
- Hooks load a model on each prompt. On a busy machine engram's hook can miss its ten seconds and give no notes. The slowest hook
  and the machine's load are in each row.

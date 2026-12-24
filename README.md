# Cogscribe

[![CI](https://github.com/greenclaw/cogscribe/actions/workflows/ci.yml/badge.svg)](https://github.com/greenclaw/cogscribe/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/scene-dark.svg">
  <img alt="Cogscribe as a steam-power machine: a prompt enters through a pipe, the recall valve draws the closest markdown notes from the brass memory tank kept under git and sends them to the agent, the check-note safety valve refuses a malformed note, the curator boiler turns the finished session into an ADD, UPDATE and INVALIDATE diff that the ledger gear commits to git, and the sweep gauge marks a stale note invalidated, dimmed but kept." src="docs/assets/scene-light.svg" width="100%">
</picture>

Curated, git-native, plain-text memory for Claude Code agents. See it at work: https://greenclaw.github.io/cogscribe/

## What it saved in our test

The same 20 short sessions, each ending with an explicit decision, run once in each kind of project:

| Project | Decisions Claude Code saved by itself | Of the rest, saved by Cogscribe's curator |
|---|---|---|
| without notes | 9 of 20 | **11 of 11** |
| with 120 notes | 13 of 20 | **7 of 7** |

Same sessions in both rows, so do not add them up. The curator ran right after the session; as shipped it starts later,
so a note usually helps from the session after next. A saved note is not yet a solved task: with the curator's note, a fresh
session then passed the task in 9 of 11 and 5 of 7 cases. All results, with the published figures of other memory tools:
[`bench/value`](bench/value/README.md); method and limits: [`METHOD.md`](bench/value/METHOD.md).

Recall is not proven yet. In a project with 405 notes, whose index Claude Code loads only in part, 26 of 48 runs passed with
Cogscribe and 19 of 48 with built-in memory alone; this may still be chance (99% interval -2 to +35 points). If Claude Code
loads your whole index, expect nothing from recall.

## What it is

Your memory is a folder of markdown files that you own and edit. Cogscribe adds a curator and semantic recall without
taking the files away from you.

- **Markdown is the source of truth.** Notes live in `memory/*.md` with YAML frontmatter, a
  `MEMORY.md` table of contents, and `[[links]]` between them. Everything stays readable,
  greppable, and versioned by git.
- **The curator saves what the session left out.** In the background, once a session has gone idle or grown long, a headless
  Claude run reads the conversation and writes a change-set of ADD / UPDATE / INVALIDATE / NOOP operations. It does not edit notes
  itself, and a note that is no longer true is marked, not deleted.
- **Automated checks guard every change-set, git gives undo.** `cogscribe curate apply` validates it
  (paths contained, required fields, unknown ops, duplicates), refuses secrets and bad `retires`,
  prints the diff, and lands it as one commit after a journal snapshot of any
  uncommitted note, so `git revert` undoes exactly the curator's change. No human approval step.
- **Recall is local and service-less.** A small ONNX embedding model (bge-m3) and a numpy index.
  No vector database, no daemon, nothing to keep running. The only thing Cogscribe itself fetches is the model, when you
  run `cogscribe setup`; it turns off the usage reports that its libraries (onnxruntime, huggingface_hub) send by default.

Each of these ingredients exists in some tool already; none combines all four. The survey and
prior-art verdict are in [`RESEARCH.md`](RESEARCH.md).

## Install

```bash
uv tool install git+https://github.com/greenclaw/cogscribe
cogscribe setup
```

Then start a new Claude Code session. `cogscribe setup` downloads the embedding model, installs the Claude Code plugin
that carries the hooks and the curator skill, and checks with a test note that recall works. It prints one line per
step, and a failed step says what to do. You can run it again at any time; `cogscribe setup --check` only reports.

You need:

- macOS 14 or later on Apple silicon, or Linux with glibc 2.28 or later (x86_64 or aarch64).
- [`uv`](https://docs.astral.sh/uv/). If the shell does not find `cogscribe` after the install, run `uv tool update-shell`
  and open a new terminal.
- [Claude Code](https://code.claude.com/docs/en/setup), with `claude` on PATH, and git.
- 0.6 GB of disk space for the embedding model (an int8 export of bge-m3) in the Hugging Face cache,
  `~/.cache/huggingface`. An interrupted download continues when you run `cogscribe setup` again. If the full
  `BAAI/bge-m3` ONNX model (2.3 GB) is already cached there, Cogscribe uses that one and downloads nothing.
- About 1.7 GB of free memory for a moment on each prompt, and about one second to load the model (measured on an Apple
  silicon Mac and in a Linux container on it, where 1.2 GB was enough; a busy machine takes longer). The model is loaded afresh each time because nothing keeps running in between.

What happens next: in a project that has notes, each prompt you type is compared with them (slash commands and
prompts under 15 characters are not). Cogscribe shows Claude the notes that fit
and that it does not see yet, and repeats one it already sees in the index only on a strong match. Many prompts therefore
get no note. Notes are markdown files in `~/.claude/projects/<project>/memory`. Once a session has been idle for half an
hour, or one still in use has gathered enough conversation older than that, the next finished response in the project
starts a headless Claude run in the background that turns what was learned into notes. Those runs use your Claude plan, at most once an hour per project.

Cogscribe does nothing at all in two cases. If Claude Code's auto memory is turned off and the project has no `memory` directory
yet, there is no store, and Cogscribe does not create one. If the `autoMemoryDirectory` setting moves the notes elsewhere,
Cogscribe does not read that directory yet; `cogscribe setup` says so when it finds the setting.

| To | Run |
|---|---|
| update | `uv tool upgrade cogscribe && cogscribe setup` |
| stop only the background curation | set `COGSCRIBE_AUTO=0` |
| pause all hooks (CLI commands keep working) | set `COGSCRIBE_DISABLE=1` (`ENGRAM_DISABLE`, its old name, works too) |
| uninstall | `claude plugin uninstall cogscribe@cogscribe`, `claude plugin marketplace remove cogscribe`, `uv tool uninstall cogscribe` |

Uninstalling keeps your notes and the model (`~/.cache/huggingface/hub/models--Xenova--bge-m3`).

## Quickstart

```bash
# index a directory of *.md notes with frontmatter
cogscribe index --dir ~/.claude/projects/<proj>/memory

# semantic recall: top-k notes, scored by relevance, importance, and recency
cogscribe recall "how do we deploy to production?" --dir <memory/> -k 5

# apply a curator change-set: validate, print the diff, write, git commit (--dry-run: diff only)
cogscribe curate apply changeset.json --dir <memory/>
```

### Live recall in Claude Code sessions

What recall adds to a prompt, at most three notes, in this order:

1. **Notes Claude cannot see.** Claude Code loads only the top of `MEMORY.md` into a session: 200 lines or
   25,000 characters, whichever comes first. A note beyond that cut, or one the index does not name, is
   reachable only through recall, so it prints on a moderate match. With built-in memory turned off, that
   is every note.
2. **Strong matches among the notes Claude can see.** Their index line is already in context, so they print
   only when the match is strong, at most two per prompt.

Known limit: in a store whose index is longer than the loaded part, the moderate match lets unrelated notes
through. On a made-up store of 400 notes, a prompt about a note Claude already sees still got 1.8 lines about
other notes.

A store whose index fits the loaded part sees few lines. Most prompts that no note helps get
none, though not all. Lines that record a rejected option (`[rejected]`, at most two) have a gate of their
own. A line the session still has in context is not printed again until a compaction, and automatic notices
(background task results, agent inbox messages; `COGSCRIBE_SKIP_PREFIXES` adds your own prefixes, one per line) get
no recall. A hook failure never blocks the prompt: it prints one `cogscribe: semantic recall is OFF - …` line instead.

When `--dir` is omitted, Cogscribe uses the directory the session started in (`CLAUDE_PROJECT_DIR`, which
Claude Code sets for hooks; by hand, the working directory) and finds the store Claude Code itself uses:
`~/.claude/projects/<slug>/memory`, named after the main repository root. So every subdirectory and git
worktree of a repository shares one store, a session keeps its store when Claude changes directory, a
submodule or nested repository has its own, and outside a repository the start directory counts.
`CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_PROJECT_DIR_NAME` are honored.

The first index of a large store takes longer than a prompt may wait, so the hook stops after
`COGSCRIBE_HOOK_BUDGET_S` seconds (default 10), recalls over the notes indexed so far, prints `cogscribe: index
is still building (<done>/<total> notes)`, and leaves the rest to a detached process. A build that failed
shows as `cogscribe: index build failed - ...` on the next prompt.

The Stop hook is cheap: it only queues the finished session's transcript path for later curation,
deduplicated per session. The LLM work happens offline: once a queued session of the same store
has gone idle, or a session still in use has enough text older than half an hour, the Stop hook starts one
detached `cogscribe curate auto` run. It fixes near-miss links and runs a headless `claude -p` with the
cogscribe-curate skill over an extract of the conversation (what you and Claude said, not the tool output). A
long session is read in parts of bounded size, one per run, each from where the last run stopped, so a
session that never ends is curated too. A failed run shows on every prompt in that store (`cogscribe:
auto-curation is OFF - ...`) until a later run succeeds. `/cogscribe:cogscribe-curate` (the plugin's skill) still
drains the queue by hand; `cogscribe pending list` / `clear` inspect it, and `COGSCRIBE_AUTO=0` stops only the
automatic runs. `cogscribe curate auto --help` lists the knobs, among them `COGSCRIBE_AUTO_IDLE_S` (how old text must
be, 1800 s), `COGSCRIBE_AUTO_MIN_CHARS` (how much of it starts a run for a session still in use, 20000) and
`COGSCRIBE_AUTO_MAX_CHARS` (how much one run reads, 400000).

The same Stop hook keeps a git journal of the store: the store directory becomes its own repository
on first use (`.cogscribe/`, the derived state, is ignored; a store from before the rename keeps `.engram/`), and every Stop commits the notes that changed (`*.md` at any
depth, deletions included, plus the store's `.gitignore`; other files stay untracked) as `cogscribe: journal
<session> (<n> files)`, under a fixed `cogscribe` identity, without your git hooks or signing. Curator
commits use the same identity. It never pushes and never blocks the session. A store that sits inside
another repository that does not ignore it is left alone, and a commit that fails is recorded in
`.cogscribe/journal-error` until the next Stop that is not blocked by a busy lock; in both cases the
recall hook says so on every prompt (`cogscribe: journal is OFF - ...`).

The write guard (`cogscribe check-note`) also refuses a note or `MEMORY.md` holding a well-known credential
format (private key, AWS, GitHub, Slack, OpenAI/Anthropic, Google keys); `curate apply` refuses such a
change-set. Store the secret's name in your keyring instead.
It also refuses a `[[link]]` that matches no note's file stem or name but matches exactly one live note
once case and `-`/`_`/spaces are ignored, naming the file stem to link instead; a link to a note not written
yet passes. `cogscribe curate fix-links [--dry-run]` rewrites the existing near misses of that kind in one commit
(byte-level, body only; ambiguous and unmatched links are left for `curate sweep`). The guard refuses only near misses
the note did not already hold.

### Curation by hand

The `/cogscribe:cogscribe-curate` skill (in `src/cogscribe/skills/cogscribe-curate/`) does in your session what the background run does:
it gathers the learnings, recalls each candidate's neighbors, decides the operation and its relation to existing notes
(compatible, contradictory, subsumes, subsumed), and hands one change-set to `cogscribe curate apply`. Before the first write
that command makes undo possible: a store that is not yet a repository is initialized with a
snapshot commit, and a store inside another
repository that does not ignore it is refused with nothing written. The output names the commit and its undo
(`git -C <store> revert <sha>`).

Skill evolution (WikiSkill, formerly `engram evolve`) moved to https://github.com/greenclaw/wiki-skill.

## Manual setup

Most people do not need this: `cogscribe setup` covers it.

**Hooks without the plugin.** Register them in `~/.claude/settings.json`, or in your organization's managed settings when
those allow only managed hooks. `cogscribe setup` sees a registered `cogscribe hook` there and then installs no plugin, so
nothing runs twice; it names the hooks below that are missing.

```json
{"hooks": {
  "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "cogscribe hook"}]}],
  "Stop": [{"hooks": [{"type": "command", "command": "cogscribe pending add"}]}],
  "PreToolUse": [
    {"matcher": "Write", "hooks": [{"type": "command", "if": "Write(**/memory/**)", "command": "cogscribe check-note"}]},
    {"matcher": "Edit", "hooks": [{"type": "command", "if": "Edit(**/memory/**)", "command": "cogscribe check-note"}]}]}}
```

If hooks cannot see your PATH, use the binary's absolute path (`~/.local/bin/cogscribe`). The plugin's hooks never block a
prompt; a hook registered by hand whose command exits 2 does.

**Versions CI tested.** `uv tool install` resolves dependencies afresh and ignores `uv.lock`; `pyproject.toml` only caps
the next major versions. To install exactly the locked versions from a checkout:

```bash
cd /path/to/cogscribe
uv export --frozen --no-hashes --no-dev --no-emit-project -o /tmp/cogscribe-constraints.txt
uv tool install --force -c /tmp/cogscribe-constraints.txt .
```

The maintainer's `zsh scripts/reinstall.sh` does this for `origin/main` (through the release worktree
`.worktrees/release`) and checks that the installed hook recalls a note. It also replaces an installed engram, this
tool's name until 2026-12-21, and leaves a link so that hooks calling the old name go on working.

**Development.**

```bash
git clone https://github.com/greenclaw/cogscribe.git && cd cogscribe
uv sync
uv run cogscribe setup --no-plugin   # the model and a self-test only
uv run pytest -q                  # model-dependent tests skip without the model
```

## How it works

Notes are `memory/*.md` with frontmatter (`name`, `description`, `type`,
`importance`, `updated`, `invalidated_by`) plus the `MEMORY.md` index. Everything else is derived.

The read path — service-less semantic recall on every prompt:

```mermaid
flowchart LR
    P([user prompt]) --> H[UserPromptSubmit<br/>hook]
    H --> R{"note beyond the loaded index:<br/>moderate match?<br/>note already in it:<br/>strong match?"}
    R -- "no" --> X([silence — nothing injected])
    R -- yes --> K["at most 3 hits, unseen notes first<br/>rank = minmax(cos)·w<sub>rel</sub> + importance·w<sub>imp</sub> + recency·w<sub>rec</sub>"]
    K --> CTX([hits land in context])
    CTX -.->|only if it matters| L3[agent reads the full note]

    style X fill:#2d333b,stroke:#768390,color:#adbac7
    style CTX fill:#1c4428,stroke:#2ea043,color:#adbac7
```

The write path — the curator decides, automated checks guard, git remembers:

```mermaid
sequenceDiagram
    actor U as User
    participant C as Claude<br/>(/cogscribe-curate skill)
    participant E as cogscribe CLI
    participant S as memory/*.md (git)

    Note over C: session learnings → candidate facts
    loop per candidate
        C->>E: cogscribe recall "candidate"
        E->>S: read (auto-rebuild index if stale)
        E-->>C: top-k neighbors (id + description)
    end
    Note over C: adjudicate each: ADD / UPDATE /<br/>INVALIDATE / NOOP + relation
    C->>E: cogscribe curate apply changeset.json
    E->>E: validate (paths, fields, ops, secrets, retires)
    alt valid
        E->>S: snapshot uncommitted notes, write, git commit (provenance)
        E-->>C: diff + commit sha (undo: git revert)
    else invalid / store inside a repo that does not ignore it
        E-->>C: error — store untouched
    end
    Note over U,S: undo any time: git -C store revert sha
```

The curator does not edit notes: its changes go through `curate apply`, each as a revertable commit. Only the
matching lines of `MEMORY.md` are written apart from it, and the journal commits them. Notes that you or Claude Code write
directly pass the write guard, and the journal commits those too.

A few design notes:

- **Scoring** is a weighted sum in the Generative Agents style, with min-max-normalized relevance.
  Raw cosine similarity is compressed into a narrow band; without normalization, importance and
  recency would drown out the actual query match. The weights are tunable.
- **Two gates.** The hook judges a note by whether the session already sees its index line. Unseen notes
  pass on their cosine alone. Visible ones need a higher score: the cosine compared with what the prompt gets
  from 50 unrelated texts, plus identifiers and rare words shared with the note. `cogscribe recall` keeps a plain
  floor (`COGSCRIBE_RELEVANCE_FLOOR`, default 0.35). It is set low so that a real match is never hidden, and 36 of 40
  off-topic test prompts still returned a note with it (2026-12-20).
- **The index is disposable.** `.cogscribe/` rebuilds from the markdown whenever notes change, batch by batch, so an
  interrupted build resumes where it stopped.

## Validation

| Bench | Headline | Fine print |
|---|---|---|
| `bench_recall.py` | semantic 100%@5 vs lexical 0%@5 | paraphrase set constructed for zero lexical overlap (n=12) — proves the semantic gap closes, not an effect size |
| `bench_curate.py` | op-accuracy 100%, contradiction-catch 100%, false-invalidates 0, over 3 runs | clean-case set, adjudicated by headless `claude -p` |
| `bench_curate.py` (hard set) | same 100/100/0 over 5 runs; confidence calibration τ=0.770, coverage 95% | confusable neighbors, value-change-vs-contradiction boundaries, cross-lingual; risk 0/60 is an upper bound (≲5% at 95% CI), not a measurement; τ gates nothing since 2026-12-17 |
| `bench_precision.py` | 400 made-up notes, half of them beyond the index cut: the unseen note prints for 20 of 20 prompts (16 under the previous rule), and 16 of 20 off-topic prompts stay silent (3 before) | synthetic, 20 prompts per kind; a prompt about a note already in the loaded index prints that note for none of 20, by design, but still 1.8 lines about other notes (3.0 before, with the right note for 19 of 20); on the coding tasks of `bench/value` the hook found the needed note beyond the index cut in 5 of 12 tasks; the int8 model gives the same counts for unseen notes and off-topic prompts on Apple silicon, Linux arm64 and emulated x86_64 |
| real prompts (data not published) | 20% of printed note lines are relevant (95% interval 8 to 33), at 0.4 lines per prompt; before, 10% (6 to 13) at 3.0 lines. No note line on 75% of the prompts no note helps, and no line at all, `[rejected]` ones included, on 43% of the prompts nothing helps; before, 0% for both. With the int8 model of new installs: 19%, 77% and 40% | relevance as graded by an LLM judge, not proof that a line changed the answer; 136 held-out prompts from one owner's projects, used a second time, so slightly optimistic; notes graded in their current text, often edited after the prompt; the 20% leaves out `[rejected]` lines, of which about 5% are relevant |
| [`bench/longmemeval`](bench/longmemeval/README.md) | a right session among the first five for 97.4% to 97.7% of 470 questions with the int8 model on user turns; plain word search 97.0% | the embedding model on raw public chats, not Cogscribe's whole path; with one vector per session over all turns it falls to 94.5% |
| `bench_quality.py` | confusables p@1 88%, negation 100%, exact-keyword 100%, RU↔EN 100%; 112-note store recalls identically to 12 notes | small n per dimension (4–12); the p@1 misses trace to scoring weights, not retrieval; one off-topic leak at cosine 0.374, inside the known 0.37–0.45 overlap band |

## Docs

- [`RESEARCH.md`](RESEARCH.md) — the landscape (academic, production, and note-native prior art),
  the mechanisms reused with attribution, and the hard axis: forgetting, contradiction, temporal
  validity, poisoning.
- [`PLAN.md`](PLAN.md) — architecture, resolved design decisions, build increments with their
  done-when criteria.
- [`CONTEXT.md`](CONTEXT.md) — the hand-run memory practice Cogscribe grew out of.
- [`CLAUDE.md`](CLAUDE.md) — working guide for agents in this repo.

## Roadmap

- A curation set on which the curator makes errors: today's risk estimate is a bound, not a measurement.
- Auto-tuned scoring weights, calibrated against the benches (`RESEARCH.md` §6).

## License

[Apache-2.0](LICENSE)

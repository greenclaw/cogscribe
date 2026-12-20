# Engram

[![CI](https://github.com/greenclaw/engram/actions/workflows/ci.yml/badge.svg)](https://github.com/greenclaw/engram/actions/workflows/ci.yml)
[![Ruff](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json)](https://github.com/astral-sh/ruff)
[![Python](https://img.shields.io/badge/python-3.11%2B-3776AB?logo=python&logoColor=white)](https://www.python.org)
[![License](https://img.shields.io/badge/license-Apache--2.0-blue)](LICENSE)

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/scene-dark.svg">
  <img alt="Engram as a steam-power machine: a prompt enters through a pipe, the recall valve draws the closest markdown notes from the brass memory tank kept under git and sends them to the agent, the check-note safety valve refuses a malformed note, the curator boiler turns the finished session into an ADD, UPDATE and INVALIDATE diff that the ledger gear commits to git, and the sweep gauge marks a stale note invalidated, dimmed but kept." src="docs/assets/scene-light.svg" width="100%">
</picture>

Curated, git-native, plain-text memory for Claude Code agents.

Your memory is a folder of markdown files that you own and edit. Engram adds the two layers a
hand-curated store lacks — semantic recall and a reviewable curator — without taking the files
away from you.

- **Markdown is the source of truth.** Notes live in `memory/*.md` with YAML frontmatter, a
  `MEMORY.md` table of contents, and `[[links]]` between them. Everything stays readable,
  greppable, and versioned by git.
- **Recall is local and service-less.** A small ONNX embedding model (bge-m3) and a numpy index.
  No vector database, no daemon, nothing to keep running. The only thing Engram itself fetches is the model, when you
  run `engram setup`; it turns off the usage reports that its libraries (onnxruntime, huggingface_hub) send by default.
- **The curator proposes, never writes.** At session end, an LLM reviews what was learned and
  emits a change-set of ADD / UPDATE / INVALIDATE / NOOP operations, with contradictions detected
  rather than overwritten.
- **Automated checks guard every commit, git gives undo.** `curate apply` validates the change-set
  (paths contained, required fields, unknown ops, duplicates), refuses secrets and bad `retires`,
  prints the diff, and lands it as one provenance commit after a journal snapshot of any
  uncommitted note, so `git revert` undoes exactly the curator's change. No human approval step.

Each of these ingredients exists in some tool already; none combines all four. The survey and
prior-art verdict are in [`RESEARCH.md`](RESEARCH.md).

## Install

```bash
uv tool install git+https://github.com/greenclaw/engram
engram setup
```

Then start a new Claude Code session. `engram setup` downloads the embedding model, installs the Claude Code plugin
that carries the hooks and the curator skill, and checks with a test note that recall works. It prints one line per
step, and a failed step says what to do. You can run it again at any time; `engram setup --check` only reports.

You need:

- macOS 14 or later on Apple silicon, or Linux with glibc 2.28 or later (x86_64 or aarch64).
- [`uv`](https://docs.astral.sh/uv/). If the shell does not find `engram` after the install, run `uv tool update-shell`
  and open a new terminal.
- [Claude Code](https://code.claude.com/docs/en/setup), with `claude` on PATH, and git.
- 0.6 GB of disk space for the embedding model (an int8 export of bge-m3) in the Hugging Face cache,
  `~/.cache/huggingface`. An interrupted download continues when you run `engram setup` again. If the full
  `BAAI/bge-m3` ONNX model (2.3 GB) is already cached there, Engram uses that one and downloads nothing.
- About 1.7 GB of free memory for a moment on each prompt, and about one second to load the model (measured on an Apple
  silicon Mac and in a Linux container on it, where 1.2 GB was enough; a busy machine takes longer). The model is loaded afresh each time because nothing keeps running in between.

What happens next: in a project that has notes, every prompt is compared with them. Engram shows Claude the notes that fit
and that it does not see yet, and repeats one it already sees in the index only on a strong match. Many prompts therefore
get no note. Notes are markdown files in `~/.claude/projects/<project>/memory`. Once a session has been idle for half an
hour, or one still in use has gathered enough conversation older than that, the next finished response in the project
starts a headless Claude run in the background that turns what was learned into notes. A long session is read in parts,
one per run. Those runs use your Claude plan, at most once an hour per project.

Engram does nothing at all in two cases. If Claude Code's auto memory is turned off and the project has no `memory` directory
yet, there is no store, and Engram does not create one. If the `autoMemoryDirectory` setting moves the notes elsewhere,
Engram does not read that directory yet; `engram setup` says so when it finds the setting.

| To | Run |
|---|---|
| update | `uv tool upgrade engram && engram setup` |
| stop only the background curation | set `ENGRAM_AUTO=0` |
| pause everything | set `ENGRAM_DISABLE=1` |
| uninstall | `claude plugin uninstall engram@engram`, `claude plugin marketplace remove engram`, `uv tool uninstall engram` |

Uninstalling keeps your notes and the model (`~/.cache/huggingface/hub/models--Xenova--bge-m3`).

## Quickstart

```bash
# index a directory of *.md notes with frontmatter
engram index --dir ~/.claude/projects/<proj>/memory

# semantic recall: top-k notes, scored by relevance, importance, and recency
engram recall "how do we deploy to production?" --dir <memory/> -k 5

# apply a curator change-set: validate, print the diff, write, git commit (--dry-run: diff only)
engram curate apply changeset.json --dir <memory/>
```

### Live recall in Claude Code sessions

Once installed, every prompt in every project is searched against that project's store. What recall adds,
in this order:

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
(background task results, agent inbox messages; `ENGRAM_SKIP_PREFIXES` adds your own prefixes, one per line) get
no recall. A hook failure never blocks the prompt: it prints one `engram: semantic recall is OFF - …` line instead.

When `--dir` is omitted, Engram uses the directory the session started in (`CLAUDE_PROJECT_DIR`, which
Claude Code sets for hooks; by hand, the working directory) and finds the store Claude Code itself uses:
`~/.claude/projects/<slug>/memory`, named after the main repository root. So every subdirectory and git
worktree of a repository shares one store, a session keeps its store when Claude changes directory, a
submodule or nested repository has its own, and outside a repository the start directory counts.
`CLAUDE_CONFIG_DIR` and `CLAUDE_CODE_PROJECT_DIR_NAME` are honored; the `autoMemoryDirectory` setting is
not. Claude Code creates the store of a new project itself unless auto memory is turned off; projects
without a store are skipped silently.

The first index of a large store takes longer than a prompt may wait, so the hook stops after
`ENGRAM_HOOK_BUDGET_S` seconds (default 10), recalls over the notes indexed so far, prints `engram: index
is still building (<done>/<total> notes)`, and leaves the rest to a detached process. A build that failed
shows as `engram: index build failed - ...` on the next prompt.

The Stop hook is cheap: it only queues the finished session's transcript path for later curation,
deduplicated per session. The LLM work happens offline: once a queued session of the same store
has gone idle, or a session still in use has enough text older than half an hour, the Stop hook starts one
detached `engram curate auto` run. It fixes near-miss links and runs a headless `claude -p` with the
engram-curate skill over an extract of the conversation (what you and Claude said, not the tool output). A
long session is read in parts of bounded size, one per run, each from where the last run stopped, so a
session that never ends is curated too. A failed run shows on every prompt in that store (`engram:
auto-curation is OFF - ...`) until a later run succeeds. `/engram:engram-curate` (the plugin's skill) still
drains the queue by hand; `engram pending list` / `clear` inspect it, and `ENGRAM_AUTO=0` stops only the
automatic runs. `engram curate auto --help` lists the knobs, among them `ENGRAM_AUTO_IDLE_S` (how old text must
be, 1800 s), `ENGRAM_AUTO_MIN_CHARS` (how much of it starts a run for a session still in use, 20000) and
`ENGRAM_AUTO_MAX_CHARS` (how much one run reads, 400000).

The same Stop hook keeps a git journal of the store: the store directory becomes its own repository
on first use (`.engram/` is ignored), and every Stop commits the notes that changed (`*.md` at any
depth, deletions included, plus the store's `.gitignore`; other files stay untracked) as `engram: journal
<session> (<n> files)`, under a fixed `engram` identity, without your git hooks or signing. Curator
commits use the same identity. It never pushes and never blocks the session. A store that sits inside
another repository is left alone, and a commit that fails is recorded in `.engram/journal-error` until
the next Stop that is not blocked by a busy lock; in both cases the recall hook says so on every prompt
(`engram: journal is OFF - ...`).

The write guard (`engram check-note`) also refuses a note or `MEMORY.md` holding a well-known credential
format (private key, AWS, GitHub, Slack, OpenAI/Anthropic, Google keys); `curate apply` refuses such a
change-set. Store the secret's name in your keyring instead.
It also refuses a `[[link]]` that matches no note's file stem or name but matches exactly one live note
once case and `-`/`_`/spaces are ignored, naming the file stem to link instead; a link to a note not written
yet passes. `engram curate fix-links [--dry-run]` rewrites the existing near misses of that kind in one commit
(byte-level, body only; ambiguous and unmatched links are left for `curate sweep`). The guard refuses only near misses
the note did not already hold.

To pause everything instantly, set `ENGRAM_DISABLE=1`. All hooks go silent without editing
settings or restarting sessions; explicit CLI commands keep working.

### Curation

The `/engram:engram-curate` skill (packaged at `src/engram/skills/engram-curate/`, linked from `.claude/skills/`) drives the write path. Claude gathers
the session's learnings, recalls each candidate's neighbors, decides the operation and its relation
to existing notes (compatible, contradictory, subsumes, subsumed), and hands one change-set to
`engram curate apply`, which validates it, prints the diff, writes and commits — no prompt. Before
the first write it makes undo possible: a store that is not yet a repository is initialized with a
snapshot commit, any uncommitted note is committed first, and a store nested inside another
repository is refused with nothing written. The output names the commit and its undo
(`git -C <store> revert <sha>`). A contradiction marks the old note with `invalidated_by:` and
keeps it; both git and the file hold the history.

### Skill evolution

WikiSkill (skill evolution, formerly `engram evolve`) moved to its own repository: https://github.com/greenclaw/wiki-skill.

## Manual setup

Most people do not need this: `engram setup` covers it.

**Hooks without the plugin.** Register them in `~/.claude/settings.json`, or in your organization's managed settings when
those allow only managed hooks. `engram setup` sees a registered `engram hook` there and then installs no plugin, so
nothing runs twice; it names the hooks below that are missing.

```json
{"hooks": {
  "UserPromptSubmit": [{"hooks": [{"type": "command", "command": "engram hook"}]}],
  "Stop": [{"hooks": [{"type": "command", "command": "engram pending add"}]}],
  "PreToolUse": [
    {"matcher": "Write", "hooks": [{"type": "command", "if": "Write(**/memory/**)", "command": "engram check-note"}]},
    {"matcher": "Edit", "hooks": [{"type": "command", "if": "Edit(**/memory/**)", "command": "engram check-note"}]}]}}
```

If hooks cannot see your PATH, use the binary's absolute path (`~/.local/bin/engram`). The plugin's hooks never block a
prompt; a hook registered by hand whose command exits 2 does.

**Versions CI tested.** `uv tool install` resolves dependencies afresh and ignores `uv.lock`; `pyproject.toml` only caps
the next major versions. To install exactly the locked versions from a checkout:

```bash
cd /path/to/engram
uv export --frozen --no-hashes --no-dev --no-emit-project -o /tmp/engram-constraints.txt
uv tool install --force -c /tmp/engram-constraints.txt .
```

The maintainer's `zsh scripts/reinstall.sh` does this for `origin/main` (through the release worktree
`.worktrees/release`) and checks that the installed hook recalls a note.

**Development.**

```bash
git clone https://github.com/greenclaw/engram.git && cd engram
uv sync
uv run engram setup --no-plugin   # the model and a self-test only
uv run pytest -q                  # model-dependent tests skip without the model
```

## How it works

The source of truth is `memory/*.md` with frontmatter (`name`, `description`, `type`,
`importance`, `updated`, `invalidated_by`) plus the `MEMORY.md` index. Everything else is derived
and disposable.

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
    participant C as Claude<br/>(/engram-curate skill)
    participant E as engram CLI
    participant S as memory/*.md (git)

    Note over C: session learnings → candidate facts
    loop per candidate
        C->>E: engram recall "candidate"
        E->>S: read (auto-rebuild index if stale)
        E-->>C: top-k neighbors (id + description)
    end
    Note over C: adjudicate each: ADD / UPDATE /<br/>INVALIDATE / NOOP + relation
    C->>E: engram curate apply changeset.json
    E->>E: validate (paths, fields, ops, secrets, retires)
    alt valid
        E->>S: snapshot uncommitted notes, write, git commit (provenance)
        E-->>C: diff + commit sha (undo: git revert)
    else invalid / nested store
        E-->>C: error — store untouched
    end
    Note over U,S: undo any time: git -C store revert sha
```

Both diagrams encode the same invariant: the LLM never writes the store. Reads flow through
recall, writes flow through `curate apply`'s checks, and only `engram` touches the files, each
write as a revertable commit.

A few design notes:

- **Scoring** is a weighted sum in the Generative Agents style, with min-max-normalized relevance.
  Raw cosine similarity is compressed into a narrow band; without normalization, importance and
  recency would drown out the actual query match. The weights are tunable.
- **Two gates.** The hook judges a note by whether the session already sees its index line. Unseen notes
  pass on their cosine alone. Visible ones need a higher score: the cosine compared with what the prompt gets
  from 50 unrelated texts, plus identifiers and rare words shared with the note. `engram recall` keeps a plain
  floor (`ENGRAM_RELEVANCE_FLOOR`, default 0.35). It is set low so that a real match is never hidden, and 36 of 40
  off-topic test prompts still returned a note with it (2026-12-20).
- **The index is disposable.** `.engram/` rebuilds from the markdown whenever notes are added,
  edited, or deleted, and is saved batch by batch, so an interrupted build resumes where it stopped.
  The files remain the authority.
- **Change-sets are untrusted input.** Paths are contained to the store, duplicate targets and
  missing fields fail loudly, and commits use explicit pathspecs so your staged files are never
  swept up.

## Validation

The instruments live in the repo; the caveats are part of the results.

| Bench | Headline | Fine print |
|---|---|---|
| `bench_recall.py` | semantic 100%@5 vs lexical 0%@5 | paraphrase set constructed for zero lexical overlap (n=12) — proves the semantic gap closes, not an effect size |
| `bench_curate.py` | op-accuracy 100%, contradiction-catch 100%, false-invalidates 0, over 3 runs | clean-case set, adjudicated by headless `claude -p` |
| `bench_curate.py` (hard set) | same 100/100/0 over 5 runs; confidence calibration τ=0.770, coverage 95% | confusable neighbors, value-change-vs-contradiction boundaries, cross-lingual; risk 0/60 is an upper bound (≲5% at 95% CI), not a measurement; τ gates nothing since 2026-12-17 |
| `bench_precision.py` | 400 made-up notes, half of them beyond the index cut: the unseen note prints for 20 of 20 prompts (16 under the previous rule), and 16 of 20 off-topic prompts stay silent (3 before) | synthetic, 20 prompts per kind; a prompt about a note already in the loaded index prints that note for none of 20, by design, but still 1.8 lines about other notes (3.0 before, with the right note for 19 of 20); the int8 model gives the same counts for unseen notes and off-topic prompts on Apple silicon, Linux arm64 and emulated x86_64 |
| real prompts (data not published) | 20% of printed note lines are relevant (95% interval 8 to 33), at 0.4 lines per prompt; before, 10% (6 to 13) at 3.0 lines. No note line on 75% of the prompts no note helps, and no line at all, `[rejected]` ones included, on 43% of the prompts nothing helps; before, 0% for both. With the int8 model of new installs: 19%, 77% and 40% | relevance as graded by an LLM judge, not proof that a line changed the answer; 136 held-out prompts from one owner's projects, used a second time, so slightly optimistic; notes graded in their current text, often edited after the prompt; the 20% leaves out `[rejected]` lines, of which about 5% are relevant |
| `bench_quality.py` | confusables p@1 88%, negation 100%, exact-keyword 100%, RU↔EN 100%; 112-note store recalls identically to 12 notes | small n per dimension (4–12); the p@1 misses trace to scoring weights, not retrieval; one off-topic leak at cosine 0.374, inside the known 0.37–0.45 overlap band |

## Guardrails

These are non-negotiable and define the design:

- Markdown files are the source of truth; every index is a rebuildable secondary.
- No running service, no external database, no daemon.
- The curator never writes durable memory directly — change-set, then checks, then a revertable commit.
- Invalidate, don't delete; never clobber curated prose.
- Curation runs offline at session end, never inline in a task.

## Docs

- [`RESEARCH.md`](RESEARCH.md) — the landscape (academic, production, and note-native prior art),
  the mechanisms reused with attribution, and the hard axis: forgetting, contradiction, temporal
  validity, poisoning.
- [`PLAN.md`](PLAN.md) — architecture, resolved design decisions, build increments with their
  done-when criteria.
- [`CONTEXT.md`](CONTEXT.md) — the hand-run memory practice Engram grew out of.
- [`CLAUDE.md`](CLAUDE.md) — working guide for agents in this repo.

## Roadmap

- An error-producing curation set (or real-usage telemetry) before auto-commit becomes a default;
  today's risk estimate is a bound, not a measurement.
- Auto-tuned scoring weights, calibrated against the benches (`RESEARCH.md` §6).

## License

[Apache-2.0](LICENSE)

# Memory stores: git journal, archive visibility, unverified claims (RES-1, 2026-12-17)

Research for engram: how memory stores are written and read today, and what engram should build next.
Read-only: product code, settings and the real stores were not changed. Experiments ran on scratch copies.

**Labels.** *Measured* numbers come from the owner's personal stores (`~/.claude/projects/-…-projects-*/memory`, 16 stores with at least one note) and from the transcripts of every `-…-projects-(engram|horde)*` session dir.
*Modelled* numbers come from a fixture: a scratch copy of the horde store (51 notes) with one simulated cleanup applied (2 invalidated archive notes holding 40 lines moved out of 40 notes, 10 pointer links to them, 2 MEMORY.md lines, 25 planted "not checked" markers in 5 phrasings).
The fixture models the owner's other project, which this research could not read.
Data and scripts are in `.horde/tasks/RES-1/`, which is untracked.

## Baseline (measured)

| fact | value |
|---|---|
| personal stores / notes | 16 / 112 |
| stores that are a git repo | 1 (engram; the memory dir is its own repo). 0 stores are nested in a parent repo |
| invalidated notes (`invalidated_by:`) | 0 in every store |
| `[[links]]` / dangling | 125 / 11: 5 target missing, 3 target in another store (notes copied out of engram at the WikiSkill move), 2 `-`/`_` drift, 1 name drift |
| free-text marker grep (`not checked`, `unverified`, `hypothesis`, `не проверено`, `гипотеза`, …) | 10 hits: 2 real unverified claims (both horde), 8 rules *about* checking (precision 20%) |
| `UNVERIFIED:` prefix in the engram and horde session logs | 40 (written by the compaction handover; `session-init.sh` tells the reader to check before restating) |

## Q1 - git journal

### Measured
- **Engram store, curator-only commits.** It has 7 commits, all from `curate apply` (2026-07-02..07-16), and none since then. Today 8 of its 13 notes are untracked and MEMORY.md is modified. Transcripts are kept 32 days (`cleanupPeriodDays`). They show that 4 of the 8 notes were made or edited by direct session Write/Edit (2026-11-24 to 12-17). The other 4 were written between July and October, before the oldest transcript. None of the 8 went through `curate apply` (no commit), so the curator saw 0% of the changes made after July.
- **Write rate.** Writes are deduplicated Write/Edit tool calls whose target is in the store; the whole transcript history (11-24..12-17) counts.
  - horde: 196 events (140 Write, 56 Edit) on 20 days, 55 files, 57 of them to MEMORY.md.
  - engram: 10 events on 3 days.
  - wiki-skill: 3 events.
  - Shell writes come on top: at least 40 Bash/REPL calls write a store (`echo … >> MEMORY.md`, `sed -i`, REPL `edit()`). This is a heuristic lower bound, because the path is matched on the same line as the write. A PreToolUse/PostToolUse hook on `Write|Edit` never sees the Bash writes.
- **Writers.** The writers are the long-lived coordinator sessions: 5 sessions for horde, 2 for engram. A coordinator in a worktree writes the main store under its own transcript slug (203 of the 255 raw horde events). Executor task sessions wrote 0 events, since they put their lessons in report.json.
- **Concurrency.** Most days one session writes a store. horde had 2 days with 2 writing sessions. The smallest gap between writes of two different sessions to one store was 11.3 min (horde); for engram it was 20 days.
- **Commit volume.** A Stop-hook batch makes 1 commit per response that wrote something. Counting a run of writes with gaps of at most 2 min in one session as one response: horde 103 batches vs 196 per-change commits, engram 7 vs 10.
- **Other writers (code and config, read only).**
  - `curate apply` (`curate.py _commit`) makes a pathspec commit only when the memory dir is its own repo. Otherwise it prints "(not a git repo - files written, no provenance commit)", or the nested variant.
  - The `check-note` PreToolUse hook sees Write/Edit only.
  - `/retro` writes `~/.claude/learnings/` and sends memory notes to the engram session.
  - The PostCompact `session-snapshot.sh` writes the session log and `~/.claude/learnings/`.
  - `engram pending` writes `.engram/`, which the engram store gitignores.
  - Neither `~/.claude/learnings` nor `~/.claude` is a git repo.
- **Size of one repo for all.** `~/.claude/projects` is 10 GB with 10,973 transcript files. All memory stores together are 1.9 MB.
- **"What did we believe at T" (scratch copy of the engram store).** The note `worktree-memory-slug-mapping` was rewritten by a curate UPDATE on 07-16.
  - `git show $(git rev-list -1 --before=2026-07-10 HEAD):worktree-memory-slug-mapping.md` returns the 07-02 belief ("the hook registration hardcodes --dir").
  - `git log -S "<old line>"` names both commits.
  - On the fixture, `git log -S` finds all 40 of 40 moved lines (159 ms per lookup), and `git show <rev>:<note>` returns 40 of 40.

### Recommended: one git repo per store, committed by a Stop-hook batch, auto-init
- The store dir is its own repo, as `curate apply` already requires.
- On every Stop, engram runs `git add -A` and commits inside the store when `git status --porcelain` is non-empty, with the message `engram: journal <session-id8> (<n> files)`. It never blocks: exit 0 on any failure. A busy `index.lock` means skip, because the next Stop commits the same working tree.
- Fold it into the Stop command that is already registered globally (`engram pending add`). Then no settings change is needed, and `ENGRAM_DISABLE=1` covers it.
- `curate apply` keeps its own provenance commit, and the journal commits whatever remains.
- **A store that is not a repo:** on the first Stop, `git init`, write `.gitignore` with `.engram/`, and make the initial commit. This applies to 15 of the 16 stores today.
- **A store nested in another repo:** never init and never commit into the parent. `engram hook` prints one line, `engram: journal is OFF - <store> is inside repo <top>` (stdout is the only channel a session sees).
- **Git history vs archive notes.** Git history replaces archive notes for line-level "what did we believe at T" (Q4). Whole-note contradictions keep `invalidated_by` (guardrail).
- **Learnings and session logs** are not journaled. They are append-only logs outside `memory/`, their archive hook moves files and never deletes them, and they are outside engram's `--dir` scope.

### Rejected
- **Per-change commit (PostToolUse on Write|Edit):** it misses at least 40 Bash/REPL writes and makes about 2x the commits (horde 196 vs 103). It also adds a hook process to every memory write.
- **Curator-only commits (today):** measured 0 commits in 5 months while 8 notes and the index changed.
- **One repo for all stores:** it shares a tree with 10 GB of transcripts. Cross-store writes are rare (3 events in 30 days, one session at the WikiSkill move).
- **Warn and leave the store un-journaled:** that is the other project's case. Curate printed the warning there and the history was lost anyway.
- **Refuse writes to a non-repo store:** a Stop or PreToolUse refusal is a gate, and the owner rules gates out. It would also block memory in 15 of 16 stores.
- **Init a repo nested inside a project repo:** it would hide the store from the parent's view, or end up committed into it by accident.

## Q2 - archive visibility

### What an agent sees today (modelled, fixture)
| path | invalidated note today |
|---|---|
| recall / `engram hook` | hidden: 0/5 queries built from moved lines returned an archive note. The source live note was in the top 5 for 5/5, now without the moved line |
| grep | 40/40 moved lines are found only in the archive notes. The grep output line shows path and text, never `invalidated_by` |
| `[[links]]` | 10 live links point into the 2 invalidated notes. Nothing marks them |
| MEMORY.md | 2 index lines advertise the invalidated notes, unmarked. MEMORY.md is loaded into **every** session |
| ls | 2 archive files listed among 53, unmarked |
| `curate sweep` | no detector for links or index lines into invalidated notes. In the fixture, retired-subject fired on the pointer lines only because the archive names contain "retired" (fixture artefact) |

Measured on the real stores: 0 invalidated notes, so nothing is visible there today. The 11 dangling links are the live problem now, and nothing reports them.

### Recommended: curate-owned archive move plus link and index integrity
- **MEMORY.md:** INVALIDATE rewrites the note's index line in the same change-set: `[invalidated -> <by>]` plus the new path, or the line is dropped. Sweep adds a kind `index-invalid` for index lines that point to an invalidated or missing note, so lines written outside curate are caught too. Modelled: 2 lines.
- **links:** an `engram hook` hit gets the suffix ` - links invalidated: <names>`, the same pattern as ` - mentions retired:`. Sweep adds the kinds `link-invalid` (modelled: 10) and `dangling-link` (measured: 11). For dangling links, sweep suggests the near match: separator or name drift (3), or a note of another store (3).
- **grep / ls:** INVALIDATE moves the note to `memory/archive/<same stem>.md`. Every grep, rg and ls line then carries `archive/`, with 2 moves in the fixture. `[[stem]]` links still resolve. Code read: discovery is `rglob`, and `check-note`'s `_in_store` accepts any parent named `memory`, so no reader changes. With the journal on, `git log --follow` keeps the note's history.

### Rejected
- **Name convention (`x.invalidated.md`):** it gives the same grep/ls signal but breaks `[[x]]` stem links. That is 10 link rewrites plus 2 index lines (modelled) instead of 0.
- **`engram ls --invalidated`:** visible only to an agent that already knows to ask, and grep, ls, links and MEMORY.md stay unmarked.
- **check-note refusing dangling or invalidated links:** Claude Code's own memory instructions allow a dangling `[[link]]` as "worth writing later", so a refusal would fight the harness. A sweep candidate is enough.
- **Recall mode with history:** git (Q1) answers history questions directly, and the personal stores have 0 invalidated notes to show.

## Q3 - unverified claims

### Measured
- **Real markers (n=2, both horde):**
  - `project_beck_and_khan.md:17`: "sandbox for subagents' Bash (unverified)". Written 2026-11-30, 17 days ago. **Moot / stale:** the dispatcher design that shipped on 12-03 closes subagent mode to the dispatcher (HORDE.md: "subagent mode is closed to it").
  - `project_child_compact_window.md:16`: "not verified how Claude Code turns AUTO_COMPACT_WINDOW into its trigger point … check one real compaction's preTokens". Written 2026-11-29, 18 days ago. **Open, partly settled:** line 13 of the same note records a /context check from 12-01, but the asked check is not recorded.
  - Both notes were edited later (12-03 and 12-17; 11-30 and 12-01) and **neither marker was touched**, so writers do not settle markers on their own.
- **Precision of free-text markers:** 2/10 on the real stores. Modelled, the 5 planted phrasings give 25/25 recall and 27/31 precision on the fixture.
- **Precedent:** the fixed `UNVERIFIED:` session-log prefix (40 uses) is collected at session start with a check-first instruction.
- **Context from the other project (lead's summary, not measured here):**
  - It had 20-30 markers, and they were made by an instruction. The coordinating session told 4 bulk-edit agents to "write 'not checked on <environment>' instead of guessing", so the markers do not come from facts that could not be checked.
  - The one marker probed afterwards took 1 minute with a read-only check (deployed image tags compared with a values file in the repo).
  - Many could have been settled at write time.
  - Together with the 2 real horde markers (one moot, one with its check named in the line), this says most markers carry a cheap check that nobody ran.

### Recommended: a fixed inline token, surfaced on recall hits, aged by sweep, retired by the curator
- **Check first:** the writer (session, agent or curator) runs the cheap read-only check first (a CLI get, `gh api`, `git grep`), and records a marker only when no such check exists or the check cannot run here.
- **Record:** `[unverified YYYY-MM-DD check: <read-only command or "none: <why>">]` at the end of the claim's own line. A fixed token gives the collector exact matches instead of 20% precision. The claim keeps its context, and settling it is one edit: replace the token with the result, or delete the line.
- **Collect at recall:** a hit note with tokens gets ` - unverified since <oldest date> (<n>)`, the same mechanism as ` - overdue:`. The agent sees it exactly when the claim is relevant.
- **Who checks:** the agent holding the hit, because checks need live context (the other project's 1-minute case).
- **Collect offline:** sweep kind `unverified-aged` (older than 14 days) feeds the curator. If newer lines in the note settle the claim, the curator drops the token. After 30 days unchecked, it retires the line by deletion; the journal keeps it (Q4).
- **No human step.** 14 and 30 days are knobs; the real n=2 is too small to fit them.
- **check-note** refuses (exit 2) a token with a bad date or with no `check:` part. Its message names the cheap-check-first rule, which is the write-time nudge. This is an automated check like the existing ones, not a human step. Free-text markers are not refused (8/10 false positives).
- **Settling later:** sweep's `unverified-aged` lists each token with its check and its age. The curator, an agent, runs the listed checks that are read-only and rewrites the line with the result.
- **engram never executes the `check:` text itself.** Notes are untrusted input (the gate's poisoning defence), so automatic execution by engram would be a command-injection path.
- **The engram-curate skill** states the convention.

### Rejected
- **Frontmatter field (`unverified: [...]`):** it copies the claim away from its line and goes stale when the line is edited.
- **Separate list note (listnote ids + `due:`):** the claim leaves the note that gives it meaning, and settling it means editing two notes. The overdue flag shows only when the list note itself is a hit.
- **Free text as today:** 20% precision (measured), and 2/2 markers survived later edits uncollected.
- **Collect at session start:** it costs context every session whatever the task. Modelled: 25 lines of about 150 chars each, and only the relevant few matter. MEMORY.md is already the session-start channel.
- **engram auto-running `check:` commands in sweep:** it executes text taken from notes, which are untrusted (poisoning). The curator agent runs them instead, after reading them.
- **check-note refusing free-text markers:** 8 of the 10 real hits are legitimate rules about checking, so it would refuse them.
- **Line-level index rows (the rejections pattern):** a whole extra index kind where a hit suffix covers the case. Add it when an unverified claim matters for prompts whose note is not a hit.

## Q4 - line-level retirement

### Measured
- Fixture (modelled cleanup): all 40 lines moved out of live notes are recoverable from git, by `git log -S` (40/40, 159 ms) and `git show <rev>:<note>` (40/40).
- Real example: the 07-16 UPDATE replaced two belief lines, and both versions can be read back.
- Without git (15 of 16 stores, and the other project), a deleted line is gone. That is why the other project moved lines into archive notes.
- Archiving instead creates 2 archive notes, 10 pointer links and 2 index lines that Q2 must then handle (modelled), and the moved lines lose their context note.

### Recommended: retire a line by deleting it; the journal keeps history; no own mechanism
- Delete it with a curate UPDATE or a direct edit, and the Q1 journal commits it. Sweep's `dated-lines` and `retired-identifier` already find candidates.
- Archive notes and `invalidated_by` stay for whole-note contradictions only.
- A store that cannot be journaled (nested in a repo) keeps the archive-note fallback.

### Rejected
- **Inline retirement markup (strikethrough or `retired:`):** stale text stays in the recall embedding and in grep. `listnote` already forbids done markers for the same reason ("delete closed items; git keeps history").
- **Moving lines to archive notes when git is on:** it duplicates history and adds the Q2 visibility load listed above.

## Build tasks (dependency order)
1. **JOURNAL-1 - Stop-hook journal** (S-M, about 100 LOC plus tests).
   - In the `engram pending add` path: commit a dirty store, auto-init a non-repo store with `.gitignore` `.engram/`, skip a nested store with a hook OFF line, skip on a busy `index.lock`, and never block.
   - Tests: init, commit, nested, busy lock, `ENGRAM_DISABLE`.
   - No settings change.
2. **DOCS-1 - recipes in the engram-curate skill and CLAUDE.md** (XS; needs 1).
   - "What did we believe at T": `git show $(git rev-list -1 --before=T HEAD):note` and `git log -S`.
   - "Retire a line = delete it."
3. **VIS-1 - sweep integrity kinds** (S; independent, gives 11 real hits today).
   - `dangling-link` with a near-match hint, `link-invalid`, `index-invalid`.
4. **VIS-2 - recall hit suffix ` - links invalidated:`** (S; bumps INDEX_STAMP; after 3, sharing its link parser).
5. **VIS-3 - INVALIDATE moves the note to `archive/` and rewrites its MEMORY.md line** (S; needs 1 so the move is journaled).
6. **UNV-1 - `[unverified YYYY-MM-DD]` token** (S; needs 1 and 2).
   - Core parse of `[unverified DATE check: …]`, hook suffix, and sweep `unverified-aged` listing each check and its age.
   - check-note refuses a token without a valid date or without `check:`.
   - The skill convention: cheap read-only check first; the curator runs the listed read-only checks; 14/30-day rule.
   - Moving the 2 real markers to the token is the curator's job, not code.

## Shared-file requests
- None for JOURNAL-1 if it is folded into `engram pending add`. A separate `engram journal` command would need one Stop line in managed-settings (claude-policy).
- UNV-1: a memory-section line in the global CLAUDE.md naming the token, so sessions write it (claude-policy).

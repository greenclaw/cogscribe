---
name: cogscribe-curate
description: Use when asked to curate session learnings into memory, save facts into a memory/*.md note store, update or invalidate agent memory notes, or run memory curation over a cogscribe-managed store
---

# Curating memory with Cogscribe

Turn session learnings into validated, committed edits of a Cogscribe memory store. You adjudicate and apply; nobody approves (owner decision 2026-12-08/14). Safety is automated: `curate apply` validates the change-set (paths contained, required fields, unknown ops, duplicate targets), refuses secrets and bad `retires`, snapshots any uncommitted note, and lands your change as one provenance commit under Cogscribe's identity (a person undoes it with `git -C <store> revert <sha>`, the sha is printed; that is never a step of yours). A store inside another repo that does not ignore it, or one git can't commit in, is refused and nothing is written.

## The two hard rules

1. **No question to the user.** Apply the change-set and the index edits yourself; do not ask for approval or wait for an answer. A refused apply (nonzero exit) is a fix-and-retry for you, not a question.
2. **Notes change only through the change-set.** Never create, edit, or delete `*.md` note files in the store with editor tools — not even "just frontmatter". If it isn't expressible as a change-set op, it doesn't happen: the change-set is what makes the provenance commit. (The `MEMORY.md` index is not a note; it is synced in step 7.)

## Flow

(The Stop hook's git journal commits any leftover store change at session end; `curate apply` keeps its own provenance commit.)

(Run every Cogscribe command as the bare `cogscribe ...`, the installed tool, through Bash.)

0. Drain the queue: `cogscribe pending list --dir <store>` — sessions the Stop hook queued since the last curation. Read each queued transcript for candidates alongside the live session. After the batch is applied (step 6), `cogscribe pending clear --dir <store> <ids...>` for the sessions you curated. An automatic run (`cogscribe curate auto`, started by the Stop hook) instead gives you its session ids and transcript paths, and there is no live session: curate only those and clear exactly them with the command it gives, also when they yielded only `NOOP`, but only after `curate apply` exited 0; an apply you could not fix leaves them queued (say why).
0a. Fix near-miss links first: `cogscribe curate fix-links --dir <store>` rewrites each `[[link]]` matching no note but exactly one note after lowercasing with `-`/`_`/spaces equal to that note's file stem (one commit, model-free; ambiguous and unmatched links stay for the sweep). Then sweep for stale memory: `cogscribe curate sweep --dir <store> --json` — read-only, model-free; prints `[]` when there is nothing. `retired-subject` candidates appear only with `--subject` (marker-word pairing via recall; mostly feature-toggle noise, so run it only when asked); with it, a stderr line `cogscribe curate sweep: retired-subject skipped - ...` means that kind was not checked: tell the user, never report the sweep as clean. Read each candidate note (and neighbour) in full, then decide; sweep ops join the same single change-set and the same apply step as everything else. Each candidate is an object with `kind`, `key`, `name`, `path`, `lines` (the matching lines, stripped, cut to 200 chars) and:
   - `dated-lines` (+ `dates`: sorted distinct ISO dates) — when a later dated line supersedes an earlier one (or the description already follows the newer line while the body keeps the old instruction), `UPDATE` the body to drop or rewrite the stale line (git keeps history). Compatible dated incident tags stay as they are (`NOOP`).
   - `retired-subject` (+ `markers`: the matched retirement words; `neighbour`: `{name, path, cosine}`, one candidate per pair) — when the neighbour describes the retired subject, `INVALIDATE` it with `invalidated_by` = the retiring note's name and relation `retired`. When it also holds mechanics that are still valid, `ADD` a subject-agnostic note carrying them and `UPDATE` every note linking `[[old-name]]` to point at the new note (find them with the Grep tool: pattern `\[\[old-name\]\]` in `<store>`).
   - `retired-identifier` (no `lines` strings: `lines` is a list of `{line, text, identifiers}` with 1-based line numbers of the file at `path`; `name`/`path` = the note naming the identifiers, or `MEMORY.md`; `retired_by`: `{name, path}` = the note whose `retires` lists them; `identifiers`: the ones it names) — if the hit note is about the retired system, `INVALIDATE` it (relation `retired`, `invalidated_by` = `retired_by.name`); otherwise `UPDATE` it to drop or rewrite the hit lines. When `retired_by.name` equals `name`, the hit is a leftover line in the retiring note itself (its statement lines, such as "X is disabled" or "stopped since <date>", are never listed) (a recipe using the old file): `UPDATE` that note to drop or rewrite the line. Read the whole hit note in the same pass for in-note contradictions too (a line saying a URL is dead and another using it as live). A `MEMORY.md` hit is fixed with the index edits of step 7.
   - `dangling-link` (`target`: the link text as written; `hint`: `{link, name, path, invalidated_by}` of a note matching after lowercasing with `-`/`_`/spaces equal, or null; `lines`: `{line, text}`) — with a hint, `UPDATE` the linking note to `[[<hint.link>]]` (to `[[<hint.invalidated_by>]]` when the hint note is invalidated, unless that is the linking note itself, e.g. "replaces [[old_note]]": then `[[<hint.link>]]` keeps the provenance, and the `link-invalid` the next sweep shows for it is `NOOP` + ack); without one, re-point the link at the note that now holds the fact (find it with `recall`), or drop the brackets when no note does. A link meant as "worth writing later" may stay: `NOOP` + ack.
   - `link-invalid` (`target`: `{name, path, invalidated_by}`; `lines`: `{line, text}`) — `UPDATE` the linking note to point at the invalidating note `[[<invalidated_by>]]`, rewriting the sentence if the claim changed. When the linking note IS the invalidating note (`name` = `target.invalidated_by`, e.g. "replaces [[old-note]]"), the link is provenance: `NOOP` + ack.
   - `index-invalid` (`name` = `MEMORY.md`; `target`: `{file, name, path, invalidated_by}`, `name`/`path` null when the file is missing; `lines`: the one index line) — drop the line, or re-point it at the invalidating note, in the index edits of step 7 (also when the change-set is empty).
   - Archived notes: the old note keeps its name and file and gets `invalidated_by` — no `history_*.md` names, no archive directory (recall ignores filenames and honours `invalidated_by`).
   - After the batch is applied, `cogscribe curate sweep --dir <store> --ack <key...>` for the candidates judged `NOOP` (applied edits change the keys by themselves; any later edit of an involved note brings an acked candidate back). Copy each whole 64-char `key` from the same candidate's entry (a prefix or typo is refused, exit 2, nothing stored), then read the printed `acked <key[:12]> <kind> <name>` lines before moving on: each must name the candidate you meant; `(no current candidate ...)` means a wrong key, except for a retired-subject one or when this batch edited a note the candidate involved (its key changed): then re-run the sweep and re-judge the re-keyed candidate.
1. Gather candidates worth remembering: user corrections (especially repeated), hard-won gotchas (dead-end → working path), decisions with rationale, durable workflow lessons. Skip trivia, one-off details, and anything the repo/git history already records.
2. Per candidate: `cogscribe recall "<candidate>" --dir <store> -k 5 --json`
3. Adjudicate against the top hits:

| Recall evidence | op |
|---|---|
| no relevant neighbor | `ADD` |
| neighbor already covers it, same or broader | `NOOP` (relation `subsumed`/`compatible`) |
| neighbor is the right note but narrower or stale | `UPDATE` that neighbor (relation `subsumes`) |
| neighbor asserts the opposite | `INVALIDATE` neighbor + `ADD` the new fact (relation `contradictory`) |

There is no DELETE. Superseded ≠ removed: `INVALIDATE` keeps the note and marks `invalidated_by`.

**Evolution (A-MEM re-touch):** for each ADD, look at its top neighbors once more — if the new fact makes a neighbor's framing or `[[links]]` stale (worth re-pointing, not wrong), include an UPDATE of that neighbor in the same change-set. These edit hand-curated prose: they go in the same change-set (one provenance commit, revertable) like everything else — never as a separate hand edit.

4. Write ONE change-set JSON for the whole batch (one op per note):

```json
{"changes": [
  {"op": "ADD", "name": "kebab-slug", "type": "feedback", "description": "one-line recall hook",
   "body": "The fact.\n\n**Why:** ...\n**How to apply:** ..."},
  {"op": "UPDATE", "target": "existing-name", "description": "new hook", "relation": "subsumes"},
  {"op": "INVALIDATE", "target": "existing-name", "invalidated_by": "kebab-slug", "relation": "contradictory"},
  {"op": "NOOP", "relation": "subsumed", "rationale": "duplicate of packages"}
]}
```

`type` ∈ user|feedback|gotcha|decision|project|reference (gotcha and feedback score highest importance). UPDATE carries only the fields you change; untouched frontmatter survives.

**Retired systems:** when a fact retires a system, the note recording it carries `"retires": [...]` (ADD or UPDATE) with every concrete identifier the store may hold: hostnames, IPs, file names, cluster or bucket names, URLs, user names. Never a generic word that also names live things (bad: a cloud vendor name). Each entry is at least 4 characters; `[]` when nothing concrete was retired. `curate sweep` then lists every live line still naming them, the recording note's own leftover lines included, and `cogscribe hook` marks such a hit with ` — mentions retired: <ids>`. check-note demands the field only when a retirement line names something identifier-shaped (an IP, URL, dotted hostname, a path with an extension, a .yaml/.conf/.kubeconfig/.pem file); a feature toggle or an API deprecation needs none.

**Ticket and PR numbers:** write them `t:#N` (the project's board), `pr:#N` (this repository's PR) or `owner/repo#N`, never a bare `#N` (`curate apply` refuses a new one). When the transcript does not show whether a number is a ticket or a PR, or which repository, never guess the prefix: drop the number and name the change by its subject (a commit subject, a title).

**Rejected options:** when the user turned an option down, write it in the body as its own line, `Rejected (<YYYY-MM-DD>): <option named in full> - <reason>` (in a Russian note: `Отклонено (<YYYY-MM-DD>): <вариант полностью> - <причина>`). `cogscribe hook` extracts such lines and shows them when a later prompt is on that topic, so the option is not offered again.

5. Only when the change-set is large or unusual: `cogscribe curate apply <cs.json> --dir <store> --dry-run` prints the diff and writes nothing — your own check, read it and fix the change-set.
6. `cogscribe curate apply <cs.json> --dir <store>` — prints the diff, writes, commits, and prints the commit sha with its undo command. Run it even when every op is `NOOP` (or the change-set is `{"changes": []}`): it then writes nothing but still makes the store a repo and snapshots it, `MEMORY.md` included, which is the undo for step 7. Exit 1 (`cogscribe curate: ...`) means nothing was written: fix the change-set and re-run; for a store refused as inside another repo, or an unwritable one, report it and skip step 7.
7. After an apply that exited 0 (never otherwise): write the affected `MEMORY.md` index-line edits directly (one-liner per fact, Write/Edit tool), then run `cogscribe index --dir <store>` (do not commit `MEMORY.md` yourself: the journal commits it at the next Stop under Cogscribe's identity). The index is the one store file Cogscribe doesn't manage: check-note runs only its secret rule there, so a wrong index edit is guarded by nothing more than the journal commit and its undo — keep each edit to the lines this batch touches. These edits drop the line of every note invalidated in the batch and add the line of every new note. A `retired-identifier` hit in `MEMORY.md` and an `index-invalid` line are fixed here even when the change-set is empty (step 6 still ran, so the snapshot exists): rewrite or drop the stale index line.

## Red flags — stop

- About to Edit/Write a store note `.md` ("just frontmatter", "faster by hand") → stop, express it as an op or leave it. (`MEMORY.md` in step 7 is the one exception.)
- Reaching for the Cogscribe source code to recall the schema → it's above, in step 4.

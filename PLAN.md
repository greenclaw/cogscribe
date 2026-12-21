# PLAN — Cogscribe build

**Decision (Option i):** build a thin, **service-less** layer over the user's own `memory/*.md`
(not adopt basic-memory's server). Rationale: (a) semantic recall is commodity but building it thin
matches the user's zero-infra/transparency values and reuses their bge-m3/pgvector muscle; (b) the
**curator is the novel value** — built regardless. Validate every increment with `claude-bench`.

## Guardrails (non-negotiable)
- **Markdown files stay the source of truth.** Any index/embedding store is a *rebuildable secondary*
  (basic-memory principle). Never the authority.
- **No running service, no external DB.** Local on-disk index (sqlite-vec or a numpy/`.npy` cosine
  over a few-hundred files). Rebuild on change; no daemon.
- **Curator NEVER writes durable memory directly.** It emits a change-set; `curate apply` validates it,
  prints its diff and lands it as one provenance commit (undo: `git revert`). (Provenance + poisoning defense.)
  *Superseded 2026-12-17 (GATE-1, owner decision 2026-12-08/14): was "a human/policy gate approves → commit".*
- **Invalidate-don't-delete** for contradictions (Zep). Git already holds history; frontmatter marks stale.
- **Don't clobber curated prose.** Evolution/UPDATE lands as a printed diff in a revertable commit, never a silent overwrite.
- **Curation runs OFFLINE** (nightly `/retro` or Stop-hook), not inline in a task (sleep-time compute).

## Architecture
```
 SoT: memory/*.md  frontmatter{ name, description, type, importance, updated, invalidated_by, links[] }
      + MEMORY.md (L1 index, one line/fact)

 (a) RECALL  (read path, service-less)          (b) CURATOR  (write path, offline + checked)
  ┌───────────────────────────────────┐          candidate fact/lesson (from session/retro)
  │ L1  MEMORY.md one-liners (always)  │            │
  │ L2  semantic top-k topic files ────┼──recall──► │ retrieve top-k similar existing notes
  │     score = recency×importance×rel │            │ LLM adjudicate → ADD | UPDATE | DELETE | NOOP
  │ L3  read full file (only chosen id)│            │ classify pair: compatible|contradict|subsume
  └───────────────────────────────────┘            │ contradict → invalidate-don't-delete (frontmatter)
     progressive disclosure (~10× tokens)          │ emit DIFF ──► validate ──► commit (undo: git revert)
     reinforce: bump updated/last_seen on hit       (optional A-MEM "evolution": re-touch linked notes, diffed)
```
*(2026-12-17, GATE-1: the write path's former "human/gate approve" step is gone; see decision 3.)*

## Increment 1 — semantic recall (a)  [START HERE]
**Build:**
- `index.py` — walk `memory/*.md`, parse frontmatter+body, embed (`description` + body head). Store
  vectors + metadata in a local `.npy`/sqlite-vec file. Rebuild on file change / `--reindex`.
- `recall.py <query|context>` — embed query → cosine over index → **score = recency × importance ×
  relevance** (Generative Agents): relevance=cosine, importance=frontmatter `importance` (default via
  `type`: gotcha/feedback high, reference low), recency=decay on `updated`. Return top-k **L2**
  (id + description), NOT full bodies. Caller reads L3 (full file) only for chosen ids.
- Wire as a recall hook / skill so surfaced facts come from semantic match, not just `description` string.
**Reuse:** basic-memory (md=SoT, index=secondary), Generative Agents (scoring), claude-mem/MemCP
(progressive disclosure), MemoryBank (reinforcement on hit).
**Embedder options (open decision):** (i) local ONNX bge-m3 int8 (already have it, `scripts/embeddings`);
(ii) a tiny local model (fastembed); (iii) the AI-gateway `/embed` if running. Prefer service-less local.
**Done when:** recall surfaces the needed note in top-k at a higher hit-rate than `description`-string
match (A/B, K≥5). ✅ **MET (2026-07-01):** semantic **100%@5 / 67%@1** vs lexical **0%** on a labelled
paraphrase set (`bench_recall.py` / `tests/test_eval.py`). Built as `embed.py`+`core.py`+`store.py`+`cli.py`;
retrieval hit-rate measured directly (needs no LLM) rather than via claude-bench's transcript harness.
Scoring uses a Generative-Agents weighted **sum** with **min-max-normalized** components — a literal
product, and un-normalized raw cosine, both let note-type/recency drown query relevance (the bench caught it).
**Validity caveats:** the set is constructed for ~zero lexical overlap (existence proof of the semantic
gap fix, NOT an effect size on realistic queries); n=12. **Quality dims measured 2026-07-07**
(`bench_quality.py`): confusables p@1 88%/hit@5 100%, negation 100%, exact-keyword 100%, RU↔EN 100%,
scale 112 notes ≡ 12-note baseline (p@1 67%, hit@5 100%, same misses — the @1 gap is the scoring-weights
knob, §6, not retrieval); off-topic abstention 2/3 (one leak inside the known cosine overlap band).
Small n per dim — smoke coverage. Still unmeasured: end-to-end effect on assistant answers (the
original claude-bench framing) — the live hook wiring now exists, so dogfooding telemetry is the path.

## Increment 2 — curator (b)  [THE NOVEL PART]
**Status (2026-07-06): increment 2 complete.** Deterministic core ✅ (`curate.py`: change-set → diff →
pathspec-only git commit; path-contained; UPDATE preserves frontmatter; INVALIDATE keeps
the note; 2026-12-17, GATE-1: the human gate that sat between diff and commit was removed). LLM adjudication ✅ (`/cogscribe-curate` skill, incl. the decision-5 evolution re-touch step).
`mem_curate` bench ✅. Auto-gate ✅ calibrated (see done-when below). Pending-store + Stop-hook ✅
(`pending.py`: enqueue on Stop, dedup by session_id, skill drains — the manual flow, auto-fed).
**Build:**
- `curate.py` — input = candidate facts (from a session transcript / `/retro`). For each:
  1. recall top-k similar existing notes (reuse (a)).
  2. LLM adjudicates op ∈ **ADD | UPDATE | DELETE | NOOP** + classify vs each neighbor
     (compatible|contradictory|subsumes|subsumed) — Mem0/Memory-R1 pattern.
  3. contradictory → **invalidate-don't-delete**: set neighbor `invalidated_by:` + supersede; ADD new.
  4. emit a **unified git diff** of all proposed edits (new file / edit / frontmatter change).
- **Commit:** print the diff, snapshot uncommitted notes, `git commit` (provenance, undo by revert). NOOP → nothing.
  *(2026-12-17, GATE-1: was "human or a policy gate approves → git commit; rejected → nothing".)*
- Optional: **evolution** (A-MEM) — on ADD, re-touch `[[linked]]` notes' framing, as diffs in the same change-set.
- Optional: **reflection/consolidation** pass (Generative Agents / sleep-time) — nightly job merges
  redundant notes, promotes 3+-recurrence learnings to MEMORY.md, evicts low-utility (the "swamping" fix).
**Reuse:** Mem0 write-engine (top-k→LLM op), AgeMem op-set, Hermes staged-diff+approve, Zep invalidate,
SSGM provenance/rollback via git, sleep-time offline cadence. *(2026-12-17, GATE-1: Hermes' approve step is no
longer reused — the staged diff is printed and committed, undo is git revert.)*
**Done when:** curator op-precision on a **labelled candidate set** → op-accuracy + contradiction-catch,
then calibrate the gate threshold like `calibrate_gate.py` (μ−Zσ over N verifier votes; since 2026-12-17,
GATE-1, the threshold is a bench measurement and gates nothing).
✅ **Instrument built + first numbers (2026-07-02):** `bench_curate.py` (12 labelled candidates, 4 op
classes, headless `claude -p`) → **op_accuracy 100%, contradiction_catch 100%, false_invalidate 0 (3/3
runs)**. *Caveats: clean-case set — an existence proof that skill rules + recall evidence adjudicate
unambiguous candidates correctly; scores are model-dependent (`--model` flag).*
✅ **Auto-gate calibrated (2026-07-06):** hard set (`curate_dataset_hard.json` — confusable neighbor
pairs, value-change-vs-contradiction boundaries, narrower-vs-refining boundaries, cross-lingual
duplicates) → **100/100/0 × 5 runs**; μ−2σ over per-change confidences (n=60) → **τ=0.770, coverage
95%, risk 0%**. Wired as `curate apply --auto-threshold`; body-UPDATEs (prose re-touches) always fell
back to the human gate (decision-3 carve-out) until 2026-12-17 (GATE-1 removed the flag and the gate; τ is now
a bench measurement only). *Honest caveat: risk=0 is vacuous — five runs produced
no op errors even on the boundary set (0/60 ⇒ error rate ≲5% at 95% CI). τ is a defensible knob, but
flipping auto-commit ON by default should wait for an error-producing set or real-usage telemetry.*

## Validation (claude-bench, both increments)
- Scenario `mem_recall`: does semantic recall find the needed fact? (hit-rate; recall on vs off).
- Scenario `mem_curate`: labelled ops → curator precision/recall on ADD/UPDATE/DELETE/NOOP + contradiction.
- Reuse `~/projects/claude-bench` harness + the calibration pattern.

## WikiSkill results
WikiSkill (skill evolution, formerly `engram evolve`) moved to its own repository: https://github.com/greenclaw/wiki-skill (results: docs/results.md there).

## Decisions (resolved 2026-07-01)
1. **Embedder** — local ONNX bge-m3 int8 (reuse `scripts/embeddings`). Service-less.
2. **Curator trigger** — **Stop-hook** (auto at session end). `/retro` stays as a manual entry point.
3. **Gate mode** — **superseded 2026-12-17 (GATE-1; owner decision 2026-12-08 and 2026-12-14): no human
   review, approval or y/N step anywhere in memory writes (2026-12-17).** `curate apply` validates, writes and
   commits; safety is the automated checks (change-set validation, secret refusal, retires validation,
   pathspec-only provenance commit after a journal snapshot, invalidate-don't-delete, Stop-hook journal) plus
   undo (`git revert`). Body UPDATEs apply like any other op. History (2026-07-01): auto-apply above a
   bench-calibrated threshold, human-review until it existed, evolution re-touches human-gated regardless.
4. **Frontmatter** — add `importance`, `updated`, `invalidated_by`. **Not** explicit `links[]` —
   parse `[[wikilinks]]` from the body (A-MEM style), no duplicate list to keep in sync.
5. **Evolution (A-MEM re-touch)** — **ON in v1**, as diffs in the change-set's revertable commit, never a
   silent overwrite (2026-12-17: the human-gate carve-out of decision 3 is gone).
6. **Scope** — **generic** tool over any `memory/*.md` dir (path as `--dir` arg). Project-agnostic.

## Non-goals (v1)
- No vector DB service, no knowledge-graph DB, no MCP server (keep it a CLI + hooks).
- v1 ships the **heuristic** rotation policy (score + decay + reinforcement + size-pressure eviction).
  Learned rotation (auto-tuned weights → bandit → RL) is a staged **research flow**, not a v1 build
  item — see `RESEARCH.md` §6. No RL policy trained blind without the claude-bench reward signal.
- Not trying to beat Zep on temporal — cheap frontmatter validity is sufficient for a personal store.

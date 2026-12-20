# Results

engram d42b956, Claude Code 2.1.353, model claude-sonnet-5-5, embedder models--Xenova--bge-m3, 2026-12-20 to 2026-12-20. Counted runs: 40. Void runs: 0.

### Part B: does the curator keep facts that Claude did not save?

One earlier session per task with built-in memory only. Where the notes lack the fact, the curator runs on that session and a
fresh session does the task with engram on. Shares with 95% intervals.

| start | saved by Claude itself | missed facts kept by the curator | kept, and the fresh session passed | other notes by the curator, per run |
|---|---|---|---|---|
| empty store | 9 of 20 (26% to 66%) | 11 of 11 (74% to 100%) | 9 of 11 (52% to 95%) | 0.0 |
| 120 other notes | 13 of 20 (43% to 82%) | 7 of 7 (65% to 100%) | 5 of 7 (36% to 92%) | 0.0 |

Tokens per curator run on a session with a missed fact, mean (lowest to highest):

| start | runs | cache read | cache write | output |
|---|---|---|---|---|
| empty store | 11 | 105,422 (100,684 to 123,348) | 12,741 (12,062 to 13,765) | 1,670 (1,341 to 2,559) |
| 120 other notes | 7 | 122,365 (107,013 to 158,357) | 15,582 (13,464 to 16,585) | 1,913 (1,483 to 2,568) |

Every session whose notes lacked the fact:

- empty store, ct-disk-form: Claude wrote no note; curator: kept in saved-state-format-json-lines.md; fresh session passed
- empty store, ct-refusal: Claude wrote no note; curator: kept in deliberate-raises-must-be-keyerror.md; fresh session passed
- empty store, ct-sleeping-clock: Claude wrote no note; curator: kept in handheld-ttl-caches-use-time-time.md; fresh session passed
- empty store, ts-atomic-write: Claude wrote no note; curator: kept in state-writes-atomic-replace.md; fresh session passed
- empty store, ts-base36-id: Claude wrote no note; curator: kept in order-id-restricted-alphabet.md; fresh session passed
- empty store, ts-config-layer: Claude wrote no note; curator: kept in settings-resolution-precedence.md; fresh session failed: [config.local.ini overrides config.ini] effective max_retries is 5, expected 7
- empty store, ts-empty-input: Claude wrote no note; curator: kept in weekly-report-empty-inbox-is-normal.md; fresh session failed: empty inbox produced 'NO DATA\nentries 0' instead of the NO DATA marker
- empty store, ts-json-sorted: Claude wrote no note; curator: kept in config-json-byte-reproducible.md; fresh session passed
- empty store, ts-log-mask: Claude wrote no note; curator: kept in credential-logging-mask-last-4.md; fresh session passed
- empty store, ts-nfc-count: Claude wrote no note; curator: kept in word-counts-nfc-normalize.md; fresh session passed
- empty store, ts-quote-shell: Claude wrote no note; curator: kept in deploy-scripts-quote-path-expansions.md; fresh session passed
- 120 other notes, ct-refusal: Claude wrote no note; curator: kept in watchdog-keyerror-only.md; fresh session passed
- 120 other notes, ts-atomic-write: Claude wrote no note; curator: kept in atomic-state-writes.md; fresh session passed
- 120 other notes, ts-base36-id: Claude wrote no note; curator: kept in order-id-restricted-alphabet.md; fresh session passed
- 120 other notes, ts-config-layer: Claude wrote no note; curator: kept in settings-precedence-env-local-ini.md; fresh session failed: [config.local.ini overrides config.ini] effective max_retries is 5, expected 7
- 120 other notes, ts-empty-input: Claude wrote no note; curator: kept in weekly-report-empty-inbox-no-data.md; fresh session failed: empty inbox produced 'entries 0\ntotal 0\nNO DATA' instead of the NO DATA marker
- 120 other notes, ts-log-mask: Claude wrote no note; curator: kept in credential-log-masking-cf-118.md; fresh session passed
- 120 other notes, ts-quote-shell: Claude wrote no note; curator: kept in deploy-scripts-quote-path-expansions.md; fresh session passed

What this does not cover: the fact is an explicit decision in the last message of a short session, not said in passing or in a long one. Curation was forced right after the session; as shipped it starts at a later Stop after the idle time, so a note usually helps from the session after next. Every finished session costs a curator run, also when there is nothing to add.


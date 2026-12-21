# Verification — AttackerTrail

> Note: 19 Dec sections below are a dated log; claims there about no live Meko run are superseded by the 21 Dec live-verified results later in this file and `docs/meko-cloud-evidence.json`.

## Pass 1 (builder, 2026-12-19)
- `python3 -m unittest discover -s tests -v` → **20 tests, all pass**
  (local store add/search/promote/knowledge/conversation/artifact/learning;
  agent scoring; contradiction detection; engine A→B recall shared-only;
  Case C allow; token metric shared<baseline; verdict learning; export;
  Meko mock-transport handshake/headers/payloads/SSE/REST; HTTP API story).
- Server smoke via curl + API: status/scenarios/run A/B/B-baseline/C,
  verdict, export; UI served. Server stopped after.
- Canonical measured metrics (A shared → B shared → B baseline → C shared):
  A 80.3 block, 3,107→631 tokens (79.7%); B shared 87.1 block, 6/6
  fingerprint, 2,971→933 (68.6%); B baseline 45.1 escalate, 0/6;
  C 13.8 allow, 2,742→1,260 (54.0%). Tokens = estimate, ceil(chars/4) of
  actual constructed payloads. No invented metrics.
- Compliance: docs/COMPLIANCE.md maps every theme-03 bullet, judging
  sub-bullet and deliverable; gaps flagged honestly (live Meko key, video,
  repo publishing, full brief text behind HackerEarth modals).

## Pass 2 (independent re-check)
- [x] Fresh agent: re-run tests + app, check docs numbers against a live
      run, check compliance table against REQUIREMENTS.md. (Done — see
      "Pass 2 (independent)" below.)

## Pass 2 (independent) — 2026-12-19, adversarial re-check

Verifier did not build this. Nothing submitted/paid/signed up. No code fixes
made (no breakage found); only this section appended + placeholder ticked.

### Tests
`python3 -m unittest discover -s tests -v` → **20 tests, OK, 0.581s** (exit 0).

### Live API checks (PORT=8877, demo mode; server stopped after)
`GET /` 200, 6,235 B; UI has story button, case picker, shared/baseline
toggle, agent cards, feed, provenance graph, verdict + export controls,
"synthetic data" + demo-mode badges. `/api/status` mode=demo, synthetic=true.
`/api/scenarios` = case-a/b/c, all synthetic=true. Canonical order
(reset → A shared → B shared → B baseline → C shared) reproduced README
**exactly**:

| Run | Risk | Rec. | Fingerprint | Tokens base→shared | Saved |
|---|---|---|---|---|---|
| A shared | 80.3 | block | 0/6 (learned+promoted) | 3,107→631 | 79.7% |
| B shared | 87.1 | block | **6/6**, relevance 0.9424, source case-a | 2,971→933 | 68.6% |
| B baseline | 45.1 | escalate | 0/6 | 2,963→1,268 | 57.2% |
| C shared | 13.8 | allow | 0/6, clearance 54.0 | 2,742→1,260 | 54.0% |

Verdict POST works (learning weights move, e.g. allow on C → 0.92 on fired
signals); export .md (5,262 B, synthetic-labelled) + .json (19,787 B) work
and register artifacts. Errors are clean JSON (unknown scenario/case 404,
bad mode/decision 400). Extra probes: B shared with no prior A = 53.5
escalate, 0/6 (no false recall); A baseline 71.9 block; C baseline 10.2
allow. Caveats found: token numbers are run-order-dependent (B baseline
after a fresh reset = 2,963→601, 79.7%, not README's 1,268 — README order
is the canonical one and is stated); following DEMO-SCRIPT literally
(verdict Block on A before B) shifts B to 89.8, B-baseline 47.8, C 15.1 —
script narration says 87/45/14, fix numbers or move the verdict click;
double verdicts are accepted and stack learning (2× Block → weights 1.12,
B risk 92.5); re-running A promotes a duplicate fingerprint and Historian
still says "no prior fingerprint" (same-scenario exclusion); running B
before A promotes B's fingerprint on a mere escalate (53.5), after which A
scores 100.0 with 6/6 "recall" from case-b.

### Compliance audit (20 rows: 8 PASS / 12 PARTIAL / 0 FAIL)
PASS: theme share-signals, connect-the-dots (contradictions in B and C),
explain-every-decision (trace+provenance+export); Meko artifacts
(`artifact_put`, SHA-256, export registers artifact); impact; technical;
innovation; documentation deliverable (architecture+Meko mapping+metrics).
PARTIAL (all live-Meko-dependent or code-level gaps, none hidden):
hard "must use Meko" (client built+mock-tested, never live-run — demo mode
alone would not satisfy it); remember-past-attacks in live mode (6/6 match
is computed from `metadata.fingerprint` on the recalled memory —
`engine.py` historian loop — which may not round-trip through
`memory_add`→`memory_promote`→`memory_search`, and promoted memories move
to the shared knowledge layer per RESEARCH-meko.md, so `memory_search` may
not return them at all; `context_search` exists in the client but is never
called by the engine); memory (private/shared scope is metadata-only in
Meko mode, search scope filter falls back to unfiltered hits); knowledge
(playbooks seeded as artifacts, searched via `knowledgebase_search` —
acknowledged gap #5 in COMPLIANCE.md; a search error would 502 the run,
only conversation writes are failure-isolated); conversations (only final
arbiter + verdict turns saved, not agent turns); decision tracing (full
trace is local; Meko gets reasoning text, not the ordered trace); learning
(weights are in-process only, feedback memory is never promoted, nothing
reloaded on restart); Postgres-in-context (inherent to Meko/YugabyteDB,
honestly not claimed as own work); sharing/collaboration (one API key,
`agent_id` attribution, no `datapack_share`/multi-user; REST
list/create/artifact/promote methods are dead code — test-only, app uses
MCP); presentation + video deliverable (script ~3:35 exists, not recorded;
number drift above); repo deliverable (tree+MIT+setup ready, not published,
not yet a git repo). Meko client spot-check vs RESEARCH-meko.md: MCP URL,
REST base, Bearer+User-Agent headers, `Mcp-Session-Id`, SSE parsing,
tool names/args for memory/conversation/artifact/promote, env vars
MEKO_API_KEY/MEKO_DATAPACK_ID — all match research; `knowledgebase_search`
arg names and datapack-id-optional behaviour are unverified. Full theme
brief + submission form still unretrieved (modal/login) — re-check before
submitting.

### Honesty
Synthetic labelled in UI/API/exports/docs; IPs are documentation ranges
(203.0.113/198.51.100/192.0.2); demo vs Meko mode badged; token figures are
real constructed-payload estimates (chars/4), labelled, reproducible in
canonical order; deterministic scoring disclosed (no LLM); no secrets in
tree (only fake test key + placeholders); .gitignore sane
(__pycache__, .env, .venv, .DS_Store). Minor overclaims: README/COMPLIANCE
list `context_search` and REST artifact/promote as if used in the run path
(they aren't); promoted memory text says "Confirmed-attacker trail" though
promotion fires on Arbiter recommendation (block *or escalate*) before any
human verdict; agents 1–3 cite retrieved memories but their scores ignore
them — shared memory only moves Historian + Arbiter bonus.

### Top weaknesses / fixes (judge-eye, ranked)
1. **Live Meko recall may silently fail** (metadata-dependent 6/6). Fix:
   parse fingerprint fields from memory *text* (already embedded), use
   `context_search` for historian recall, live-test A→B with monu's key
   before recording; keep demo fallback honest.
2. **Promotion before human confirmation + duplicates/no dedup** poisons
   memory (B-first order, re-runs; Meko has no dedup). Fix: promote on
   human Block verdict (or label "suspected"), dedup by fingerprint hash,
   allow same-scenario recognition or explain exclusion in UI.
3. **"Agents" are sequential deterministic functions; retrieved context
   doesn't change agents 1–3.** Fix: let cited memory adjust scores
   (e.g. known-device/clearance evidence), or frame honestly as auditable
   scoring agents; optionally add LLM narration hook actually wired.
4. **Token counterfactual is a strawman + order-dependent** (full case file
   re-sent every step; baseline mode still queries the store for sizing,
   burning Meko quota). Fix: fairer baseline (slice + prior findings),
   skip measurement searches in baseline Meko mode, state canonical order.
5. **Only 3 hardcoded cases, no custom input/persistence** caps impact +
   technical scores; demo-script number drift; double-verdict learning
   farming. Fix: "paste your own case" form or 2–3 more scenarios
   (partial fingerprint 3/6, returning benign), one-verdict-per-case lock,
   correct script numbers, README screenshot.

### Verdict
Ready for monu approval of the *build* — yes, with eyes open: demo is
complete, honest and reproducible; submission is NOT ready until live Meko
run (fix #1), video, public repo, and brief/form re-check are done.

## Fix pass (post Pass 2) — 2026-12-19

Addressed Pass 2's ranked weaknesses 1–5. Nothing submitted/paid/signed
up. Zero-dependency stdlib kept; demo mode still key-free.

### Fixes
1. **Live-Meko recall robustness** — new `attackertrail/fingerprint.py`:
   promoted trails embed a parseable token block in the memory *text*
   (`[attackertrail:fingerprint v=1 hash=… status=… device_canvas=… …]`);
   recall parses text first, metadata is fallback only, and a block whose
   hash doesn't match its fields is ignored (tamper guard). Historian
   recall now calls unified `context_search` (Meko buckets normalized,
   trail hits accepted from any bucket incl. knowledge layer; local
   equivalent merges shared memory + knowledge), falling back to
   `memory_search` on failure or no matching trail. Knowledge search /
   seeding failure degrades to a trace note — never a 502. Scope filter
   no longer leaks known-private memories via unfiltered fallback (only
   metadata-lost hits pass). Tests: metadata-stripped recall still 6/6
   `parse_source=text`; context_search-down fallback; knowledge-down run
   completes; tamper guard.
2. **Poisoning/dedup** — promotion on Arbiter recommendation is labelled
   **suspected** trail (confidence 0.70) in text/UI/trace; human Block
   verdict appends a shared status memory upgrading to **confirmed**
   (1.00), Allow marks **disputed** (0.20, no bonus/adjustment, learning
   downweights); latest status per hash wins on recall. Dedup by
   fingerprint hash (in-process registry + store search): re-running
   Case A promotes nothing new, Historian says "prior run of this same
   scenario (already in shared memory — recognised, not re-learned)".
   B-before-A escalate promotes suspected only; A then matches 6/6
   *suspected* from case-b. Benign clearances deduped likewise.
3. **One-verdict lock** — second verdict on a case run raises
   `VerdictLockedError` → HTTP **409**; learning/trace unchanged; UI
   disables verdict buttons after a verdict.
4. **Baseline fairness/quota** — Meko-mode baseline skips store searches
   entirely (test asserts 0 search calls; counterfactual reported not
   measured). Token metric now three-way (full-file upper-bound baseline
   vs leaner siloed-slice vs shared; shared can cost more than
   siloed-slice and docs say so). Run-order dependence documented in
   README/SUBMISSION/DEMO-SCRIPT/metrics method. DEMO-SCRIPT numbers
   re-measured from the literal click flow (verdict Block on A first).
5. **Docs honesty + agent adjustment** — REST datapack list/create now
   wired as ensure-on-startup when a key is present but no datapack id
   (reuse `attackertrail` datapack or create; failure warns, doesn't
   crash); REST artifact/promote explicitly labelled utility/fallback
   only. Agents 1–3: cited memory that actually matches the case
   fingerprint/clearance modestly adjusts scores (max +6 at 6/6
   confirmed, scaled by match × confidence; −4 clearance; disputed = 0)
   with trace + finding + UI explanation; mere citation moves nothing.
6. **Partial-match scenario** — Case D (Day 31, 3/6 fields) added:
   escalate after A, allow alone. Paste-custom-signals input skipped:
   partial scenario covers the judge-eye gap with far less destabilising
   surface (input validation, UI form, scoring edge cases) — noted as a
   possible post-submission addition.

### Verification (real re-runs)
- `python3 -m unittest discover -s tests -v` → **38 tests, OK** (was 20;
  +18: text-parse/tamper, metadata-stripped recall, context_search
  fallback, knowledge degradation, dedup, suspected/confirmed/disputed,
  B-before-A, verdict lock, Meko-baseline zero-search, agent adjustment,
  Case D, fair metrics, Meko context_search normalization, scope leak,
  ensure_datapack, HTTP 409).
- Live server (demo mode, curl, server stopped after): canonical
  `reset → A shared → B shared → B baseline → C shared → D shared` and
  literal demo-script flow `reset → A → Block verdict → B shared →
  B baseline → C → D → export` both reproduced the numbers now in
  README/DEMO-SCRIPT/SUBMISSION exactly; second verdict → 409; export
  .md 7,664 B / .json 24,872 B (Case D, demo flow).

Canonical metrics (no verdicts between runs; B trail suspected):

| Run | Risk | Rec. | Fingerprint | Full-file → shared tokens | Saved | Siloed-slice |
|---|---|---|---|---|---|---|
| A shared | 80.3 | block | — (suspected promoted) | 3,116 → 640 | 79.5% | 788 |
| B shared | 81.4 | block | 6/6 suspected, rel 0.9172, parse=text | 3,360 → 1,495 | 55.5% | 1,105 |
| B baseline | 45.1 | escalate | 0/6 | 2,963 → 1,373 | 53.7% | 708 |
| C shared | 13.8 | allow | 0/6 cleared | 2,742 → 1,364 | 50.3% | 605 |
| D shared | 50.9 | escalate | 3/6 suspected, rel 0.7428 | 3,177 → 1,744 | 45.1% | 1,023 |

Literal demo-script flow (Block verdict on A confirms trail): A 80.3 →
B shared **94.4 block, 6/6 confirmed**, 3,335→1,344 (59.7%); B baseline
47.8 escalate; C 15.1 allow; D 56.4 escalate 3/6 confirmed.

### Remaining known limitations (unchanged / honest)
- Still **not live-tested against a real Meko datapack** (needs monu's
  key): `knowledgebase_search` arg names, datapack-id-optional behaviour,
  whether artifact-seeded playbooks are returned by knowledge search, and
  real context_search bucket shapes remain mock-verified only. Recall no
  longer depends on metadata, but a live A→B run is still required before
  recording/submitting.
- Learning weights are in-process only (feedback memory written shared,
  not reloaded on restart); conversations save arbiter + verdict turns,
  not every agent turn; full decision trace is local (Meko gets reasoning
  text); private/shared scope is metadata in Meko mode; one API key, no
  multi-user sharing.
- 4 seeded synthetic cases, no custom-signal input (see fix 6 note);
  deterministic scoring (no LLM); token figures are chars/4 estimates and
  run-order dependent.
- Video, public repo, and full brief/form re-check still pending monu
  steps. Submission still NOT ready until live Meko run + video + repo.

### 20 Dec 2026 — genre-4 movie, detective voice A, submission package
- Detective voice A locked in local site + demo artifact v8; public demo
  link re-shared to that version. B suspense is sample-only, not used.
- Fresh-copy judge test in clean temp dir: 38/38 tests pass; server home
  200; narration MP3 served; canonical API scores exact
  (80.3/81.4/45.1/13.8/50.9); JS syntax OK; secret scan clean.
- README rewritten detailed/simple; SUBMISSION, COMPLIANCE,
  SUBMISSION-READY, DEMO-SCRIPT updated; docs/JUDGE-REVIEW.md added
  (78/100 today, ~85 with live Meko + public GitHub + verified video).
- Monu pre-authorized ContextCon submission 2026-12-20 without asking
  again (this entry only). Scheduled 16 Jan 2027 10:00 AM IST, fallback
  17 Jan 2027, deadline 17 Jan 2027 11:59 PM PT.
- Still pending at this note: animated detective video final verify,
  GitHub push/auth, live Meko key test, HackerEarth form fields.

## Improvement round — 21 Dec 2026 (toward 100/100)

Five specialist audits (Meko / innovation-impact / technical /
presentation / compliance) re-scored honestly at ~76.1/100 before this
round (earlier 79 was generous: Presentation 7.6 not 9, Impact 20).
Fixes integrated and verified:

- **Real Meko live run PASS** on local open-source Meko 1.20261215.0
  (SQLite, not YugabyteDB): fresh datapack, Case A subprocess →
  Case B recalled 6/6 from case-a across restart, blocked 78.2 in
  Meko mode (demo 81.4), baseline 45.1, Case C 13.8 allow, playbook
  knowledge search + artifact round-trip pass. Evidence:
  `docs/meko-live-evidence.json`. Live debugging fixed real contract
  issues: conversation_id required on tools, structuredContent
  `{"result": "<json>"}` unwrap, context_search `results` buckets +
  chunk_text, multipart knowledge upload, datapack_name field.
- **Synthetic cohort evaluation**: 2,700 seeded trials, returning
  block recall 95.0% shared vs 0.0% baseline, genuine hard-block
  0/600, drift cliff + slow-down evasion published (`docs/EVALUATION.md`).
- **Technical**: honest sign chips from engine fields, story numbers
  from actual results, CSRF/Host/Content-Type guards, lock/body fix,
  CSP, gzip/Range/ETag, a11y. **Presentation**: mobile scene-first,
  caption/mute fix, step-gated markers, README hero/judge check.
- Tests **104/104** (fresh-copy too), canonical demo scores exact
  80.3 / 81.4 6/6 / 45.1 / 13.8 / 50.9, home + health 200.
- Honest re-score **87.7/100** (Meko 24.5, Impact 22, Technical 19,
  Innovation 13.5, Presentation 8.7). ~92 with Meko Cloud + public
  GitHub + hosted video + video visual patch. 100 is not honestly
  reachable by deadline (needs real data/users, multi-member proof).

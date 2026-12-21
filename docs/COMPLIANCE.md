# Compliance — AttackerTrail vs the official ContextCon description

Line-by-line mapping against the official HackerEarth ContextCon page
(researched 2026-12-19; see `../RESEARCH-rules.md` and `../RESEARCH-meko.md`).
Re-checked 2026-12-19 evening against
https://www.hackerearth.com/lp/challenges/contextcon (accessed
2026-12-19): no mismatch found — Theme 03 brief bullets, 17 Jan 2027
11:59 PM PT deadline, deliverables (recorded demo <5 min; public GitHub
repo with setup instructions; documentation optional), judging weights
(Meko 30 / Impact 25 / Technical 20 / Innovation 15 / Presentation 10),
and the Meko requirement ("Every project must use Meko as its context
layer") all match this doc. Full theme-brief modal text and
login-walled submission-form fields remain unverified (needs live
browser / signed-in check).
Status key: ✅ done & demonstrable now · 🔑 needs monu's Meko key ·
🎥 video/repo package step.

## Hard requirements

| Official requirement | How AttackerTrail satisfies it | Evidence | Status |
|---|---|---|---|
| "Every project must use Meko as its context layer. You can pair it with any model and any MCP client." | Meko is the context layer by design: one datapack holds memory/knowledge/conversations/artifacts/traces for all 5 agents + human. `MekoContextStore` implements the real MCP + REST client; demo mode is a local mirror of the same datapack model so judges can run it key-free. | `attackertrail/context_store.py`; mock-transport tests verify exact MCP payloads/headers | ✅ live-verified Meko Cloud + local Meko 21 Dec 2026 (`docs/meko-cloud-evidence.json`) |
| Pick ONE of 8 themes | Theme **03 Agentic fraud detection — "Remember the Attacker"** only. Token metrics and decision tracing are supporting evidence, not a second theme. | UI header, README, submission draft | ✅ |
| Solo OK (teams 1–4), 18+, free, virtual | Solo build; zero-cost stack (stdlib only, Meko free tier). | README quickstart | ✅ |
| Submit by 17 Jan 2027 11:59 PM PT | Submission text ready; monu pre-authorized submission 2026-12-20 without asking again (this entry only). Scheduled submission 16 Jan 2027 10:00 AM IST (day before submission date), fallback check 17 Jan 2027 10:00 AM IST. | `docs/SUBMISSION.md`, `docs/SUBMISSION-READY.md` | ✅ scheduled |
| Deliverable 1: recorded demo video < 5 min | FINAL v3 hybrid video `attackertrail-demo-video-FINAL-v3.mp4` (3:11, no narration after 2:39): cute-agent animated detective story (five distinct fuzzy agents + hooded thief, one softer voice, burned captions) + 26 s real screen-recording proof of the actual website (Day 0 BLOCK 80.3, Day 23 BLOCKED 81.4 6/6, Day 24 ALLOW 13.8) + final GitHub card; notes/proof captions in repo (`VIDEO-NOTES.md`, `attackertrail-proof-captions.srt`). | MP4 file exists locally but is **gitignored (not in repo)**; `attackertrail-demo-captions.srt`, `VIDEO-NOTES.md` in repo | ✅ file generated · 🎥 hosting/link still to verify at submission |
| Deliverable 2: public GitHub repo + setup instructions | Push-ready tree, MIT license, detailed simple README (demo + Meko). Target https://github.com/alfrid420/attackertrail — push authorized by monu; verify public/current before submitting. | `README.md`, `LICENSE` | ⚠️ verify push/auth |
| Deliverable 3: documentation (optional; treated as required) — architecture, how Meko is used, token/relevance metrics measured | README architecture + Meko mapping; measured token table + relevance scores in trace/UI; this compliance doc. | `README.md`, `docs/` | ✅ |
| Optional extra (NOT an official deliverable; no live link required): browser demo port | Shared publicly with monu's approval: https://muse.ai/s/attackertrail-demo-lq6xgnxfh9pxtxz/7YMKuyrtNl8GwLBby0eqFXsDqqnD3IfUU_2AwLdW098 — a browser port for quick viewing only; the Python repo here is canonical. Text-fetch re-check 2026-12-19 evening was blocked (`control_plane_destination_blocked`), so public opening/interactivity is unverified in that pass; live-browser click check still needed before citing it. Meko Cloud live test PASS 21 Dec 2026. | shared link (above) | ⚠️ unverified opening · ✅ Meko Cloud live PASS |

## Theme 03 — "Remember the Attacker" bullets

Official: *"Account takeover leaves a trail. Make sure your agents share it."*
Bullets: **Share signals · Connect the dots · Remember past attacks · Explain every decision**

| Bullet | Implementation | Demo evidence |
|---|---|---|
| Share signals | Each agent writes its finding to memory (private), reads shared memories with relevance scores, and cites memory ids. Agents 1–3 scores are signal-based plus a modest explained adjustment when cited memory actually matches the case fingerprint/clearance. Arbiter promotes what the whole team must keep. | Feed shows `memory-read`/`memory-score-adjustment`/`agent-finding` events; agent cards show citations + adjustment |
| Connect the dots | Arbiter combines device/identity/transaction/history evidence, adds fingerprint-match bonus / clearance discount, and **flags contradictions** (e.g. moderate session + known attacker; scary signals + cleared identity) instead of averaging blindly. | Case B contradiction banner; Case C false-positive contradiction |
| Remember past attacks | Attacker fingerprint (device canvas, typing cadence, mouse pattern, mule network, session timing, recovery path) promoted private→shared on Day 0 as a **suspected** trail (human Block confirms, Allow disputes; deduplicated by fingerprint hash); recalled cross-victim on Day 23 (6/6 fields, parsed from memory **text** so metadata round-trip loss cannot break it) and partially on Day 31 (3/6, Case D). Benign clearances are remembered too. | Case B historian finding (suspected 81.4 canonical / confirmed 94.4 after Block verdict) + provenance edge to Case A memory |
| Explain every decision | Ordered, replayable decision trace (every read/write/promote/citation/contradiction/verdict), provenance graph (who wrote/read what), per-agent evidence lists, exportable case artifact (.md/.json). | Feed replay, SVG graph, Export buttons |

## Judging criteria

### Use of Meko — 30%
Official sub-bullets: *"Using all parts of the context — conversations, memory,
learning, knowledge, artifacts, and decision tracing"* · *"Blending the use of
data infrastructure, Postgres inside the context"* · *"Sharing context and
collaboration to improve it"*

| Context part | Where used | Meko tool / endpoint (real mode) | Status |
|---|---|---|---|
| Memory | Agent findings (private), suspected/confirmed/disputed attacker trails + benign clearances (promoted shared, hash-deduplicated), relevance-scored recall parsed from memory text | `memory_add`, `memory_search`, `memory_promote`, `context_search` (Historian primary path, `memory_search` fallback) | ✅ · 🔑 live |
| Knowledge | 4 fraud-playbook docs (SIM-swap ATO, drain/mule, benign lookalikes, fingerprinting) cited by Historian with relevance; search failure degrades to a trace note, never a failed run. **Audit correction (21 Dec): docs stored as datapack artifacts are not by themselves searchable via `knowledgebase_search`** — artifact seeding alone does not make knowledge retrievable in Meko. Knowledge-upload path implemented (multipart presigned upload) and **live-verified on Meko Cloud and local open-source Meko 21 Dec 2026** — playbook search returned the SIM-swap playbook (`docs/meko-cloud-evidence.json`).  | `knowledgebase_search` + `context_search` knowledge bucket | ✅ live-verified Cloud + local |
| Conversations | One conversation per investigation; investigation + analyst verdict turns saved with reasoning (async memory extraction on Meko side) | `conversation_create`, `conversation_add_message` | ✅ · 🔑 live |
| Artifacts | Exported case file (.md/.json) with SHA-256 content hash, stored in datapack. The hash is a **corruption/mismatch check** against the recorded hash — it is **not forgery-proof**: anyone who can edit the file can recompute a matching hash (no signature or trusted anchor) | `artifact_put` (MCP, run path). REST artifact helper exists as utility/fallback only | ✅ · 🔑 live |
| Decision tracing | Ordered trace of every event; persisted via conversation reasoning turns + trace store; replayed in UI feed | `conversation_add_message` (reasoning), local trace mirror | ✅ · 🔑 live |
| Learning | One human verdict per case run (second → HTTP 409, no stacking). Verdicts reweight fired signals (block +0.06, escalate +0.03, allow −0.08; capped 0.70–1.30) and confirm/dispute the trail. Weights are in-process (feedback memory is written shared, but weights are not reloaded on restart — honest limitation) | feedback memory (`memory_add`, shared) + local weights | ✅ · 🔑 live |
| Postgres inside the context | Meko datapacks run on YugabyteDB (distributed PostgreSQL). We use it through the datapack; we do not operate Postgres ourselves and don't claim otherwise. | Meko Cloud substrate | 🔑 inherent to Meko mode |
| Sharing / collaboration | 5 agents + human analyst share one datapack; private→shared promotion is the sharing step; provenance shows every cross-agent read. **Governance, honestly:** roles are **enforced in code** (`attackertrail/governance.py` — contributors cannot write shared/promote, arbiter-only promotion, human-only verdict/feedback, viewer read-only), mirroring Meko datapack roles. Limit: Meko calls still run under a **single owner API key**, so this is application-level enforcement, not Meko multi-member access control; no multi-user `datapack_share` yet. REST is used only for datapack ensure-on-startup (list/reuse/create when `MEKO_DATAPACK_ID` unset); REST promote/artifact helpers are utility-only | datapack + `agent_id` attribution; `memory_promote` (owner/maintainer) | ✅ · 🔑 live |

### Impact & usefulness — 25%
Real problem (account takeover), real users (fraud/ATO teams), and a
demonstrated failure mode of siloed scoring: baseline run of Case B misses
the attacker link (45.1, escalate-only) while shared memory blocks it
(81.4 with a still-suspected trail in canonical order; 94.4 once a human
Block verdict has confirmed the trail, as in the demo script).
False-positive guard (Case C, allow 13.8) and partial-match escalation
(Case D, 3/6 → escalate 50.9) show the customer-experience and
proportionality sides. Token comparison is labelled fairly: the full-file
baseline is an upper-bound siloed design, and a leaner siloed-slice figure
is reported alongside (shared memory can cost more than that; its win is
recall quality). Figures are run-order dependent; orders are stated.
Burden/harm/base-rate, honestly: the beneficiary is the second victim
(and the analyst deciding before payout); the cost is governing the
memory (reviewing suspected trails, disputes, step-up verification for
partial matches) and the harm of a false match is a delayed/blocked real
customer plus stored behavioural fingerprints, which are personal data
needing retention, deletion and dispute handling. Seeded synthetic cases
prove the mechanism, not a real repeat-attacker rate or false-positive
rate — no external statistics are claimed. In production, suspected or
partial matches should mean step-up verification; auto-block should be
reserved for human-confirmed trails.

### Technical execution — 20%
Working zero-dependency app (`python3 app.py`), layered architecture
(UI → API → engine → agents → context store), deterministic auditable
scoring, the full test suite
(`python3 -m unittest discover -s tests -v`; store, agents,
contradictions, engine story,
token metric, HTTP API incl. verdict-lock 409, Meko mock-transport
payloads/SSE/REST, metadata-stripped text-parsed recall, context_search
fallback, knowledge-failure degradation, hash dedup, suspected/confirmed/
disputed lifecycle, Meko-baseline zero-search, partial-match Case D),
graceful
errors, no external assets/CDN.

### Innovation — 15%
Cross-case attacker **fingerprint recall** (remember the trail, not the IP),
**memory provenance graph**, **contradiction detection** between agents,
**measured token counterfactual** (full-file vs siloed-slice vs shared
payloads constructed and measured on every run), suspected→confirmed/
disputed trail lifecycle with hash dedup, benign-clearance memory
(remember who *not* to block).

### Presentation — 10%
Animated detective-story movie website (genre-4 paper poster, five agents
around the shared-memory orb, detective narration + captions), animated
multi-character submission video, README with measured metrics, demo
script, submission text, this compliance table, honest labelling
(synthetic data, demo vs Meko mode, estimate method).

## Honest gaps / pending monu steps

1. ✅ **Meko Cloud verification** — PASS 21 Dec 2026, all checks
   (`docs/meko-cloud-evidence.json`): Day 0 80.3 block → Day 23
   78.2 block, 6/6 from case-a, baseline 45.1, benign 13.8 allow,
   playbook search + artifact round-trip. Local OSS also PASS.
2. 🎥 **Demo video** (<5 min) — animated detective video file generated
   locally; the MP4 is gitignored and **not in the repo**. Host/upload
   per HackerEarth form and verify the final link opens.
3. 🎥 **Public GitHub repo** — push authorized; if `gh` auth is missing,
   monu must complete secure GitHub sign-in once, then push and verify
   https://github.com/alfrid420/attackertrail is public and current.
4. ⚠️ **Full theme-brief text** behind HackerEarth interactive modals was
   not retrieved in research; re-check brief + submission form fields
   (login-walled) before submitting, in case of extra required fields.
5. Knowledge in Meko mode: playbook docs stored as datapack artifacts
   are **not searchable** via `knowledgebase_search` (audit finding,
   21 Dec) — artifacts and the knowledge base are different stores. The
   knowledge-upload path is live-verified on local Meko and Meko Cloud
   (playbook search returned the SIM-swap playbook, 21 Dec 2026;
   `docs/meko-cloud-evidence.json`).
   

# AttackerTrail — Remember the Attacker

## He returned. They remembered.

**ContextCon · Theme 03 — Agentic fraud detection ("Remember the Attacker")**
**Team: Monu Solo · Monu Mishra**

A stranger slips into someone else's bank account on **Day 0** and reaches
for the money. Five AI agents are watching. They save his trail — every
little sign — in **one shared memory**.

**Twenty-three days later** he returns: a new victim, a new address. But
something feels familiar. One by one, the signs match. **Six of six. Same
attacker. Blocked before payout.**

Without memory, the same case is missed. The next day, a real customer is
allowed through. That is AttackerTrail: five fraud agents who remember,
and a human who makes the final call.

> All data is **synthetic**. Scoring is deterministic and reproducible.
> Demo mode mirrors the Meko datapack locally so anyone can run it with no
> key; live Meko testing is still pending the owner's free key (honest
> status below — no live Meko run is claimed).

---

## ▶ Run it in 30 seconds (zero installs)

You need **Python 3.10 or newer**. Nothing else. No installs, no key,
no account.

```bash
git clone https://github.com/alfrid420/attackertrail.git
cd attackertrail
python3 app.py
```

Then open **http://127.0.0.1:8765** in your browser.

What you will see:

1. A paper-poster movie scene: the bank, the hooded attacker, **five
   named agents** around a glowing shared-memory orb, and the orange
   attacker trail. It is obvious at first glance: a multi-agent system
   catching the hacker.
2. The story **plays by itself** in about 30 seconds (muted — browsers
   require a tap for sound): Day 0 attack → trail saved → Day 23 return →
   **BLOCKED 81.4, 6/6** → without memory missed (45.1) → Day 24 real
   customer allowed (13.8). Captions are always on.
3. Tap **🔊 Play with voice** for the final narration: a suspicious
   detective true-story voice (chosen by monu), simple English, captions
   in sync.
4. Scroll down for full judge details, or open **"Try a single case"** to
   run Cases A–D yourself and give the human verdict.

Stop the server with `Ctrl+C`. To use a different port:
`PORT=9000 python3 app.py`.

### Run the tests

```bash
python3 -m unittest discover -s tests -v
```

**44 tests, no network, no key.** They cover the canonical scores,
fingerprint recall, suspected/confirmed/disputed trail lifecycle, hash
dedup, contradiction detection, token measurement, the HTTP API
(including the one-verdict lock, HTTP 409 on a second verdict), and the
Meko client payloads via mock transport, plus server hardening
(health endpoint, input validation, security headers).

### Judge verification in 60 seconds

1. `python3 -m unittest discover -s tests` → **44 tests OK**.
2. `python3 app.py` → open http://127.0.0.1:8765 — five agents, hacker
   and shared memory visible in the first two seconds; story auto-plays.
3. `curl http://127.0.0.1:8765/api/health` → `{"ok": true, ...}`.
4. In "Try a single case": run Day 23 **without** memory (45.1, missed),
   reset, run Day 0 then Day 23 **with** memory (81.4, 6/6, blocked).

### Troubleshooting

| Problem | Fix |
|---|---|
| `python3: command not found` | Install Python 3.10+ from python.org, or try `python app.py` on Windows. |
| Port 8765 already in use | Run `PORT=9000 python3 app.py` and open http://127.0.0.1:9000 |
| Page opens but story does not move | Your device may prefer reduced motion — use **Next** to step through, or tap **Play with voice**. |
| No sound | Audio only starts after you tap **Play with voice** (browser rule). Captions always show. |
| Meko mode badge not showing | That means demo mode (no key set) — expected. See Meko setup below. |

---

## The story, case by case

Canonical order: `reset → A shared → B shared → B baseline → C shared →
D shared`, **no human verdict in between** (so the Day 23 trail is still
*suspected*). Numbers are from a real run of exactly this order through
the HTTP API; risk/token figures are run-order dependent, and every table
states its order.

| Case | What happens | Risk | Decision | Trail |
|---|---|---:|---|---:|
| **A · Day 0** first attack | SIM swap → password reset → recovery change → drain to a new mule payee. Five agents investigate; the fingerprint is promoted to shared memory as a *suspected* trail (confidence 0.70). | **80.3** | **Block** | trail saved |
| **B · Day 23** attacker returns | Different victim, different IP, smaller probe. Session signals alone look moderate — but the Case Historian recalls Day 0. | **81.4** | **Block before payout** | **6/6 match** |
| **B again · without memory** | Same case, siloed agents, no shared-memory reads. The link is missed. | 45.1 | Escalate only | 0/6 |
| **C · Day 24** real customer | Travelling, new city, large transfer — scary on the surface, but her own 4-year device, biometrics pass, own-name payee. Contradiction flagged and resolved; clearance remembered. | 13.8 | **Allow** | 0/6, cleared |
| **D · Day 31** partial trail | New device and mule cluster, but typing, mouse and 02:14 session repeat Day 0. Partial evidence escalates to a human — it does not convict. | 50.9 | Escalate | 3/6 |

If a human clicks **Block** on Case A first, the trail becomes
*confirmed* and Day 23 scores **94.4** (see
[docs/DEMO-SCRIPT.md](docs/DEMO-SCRIPT.md) for that exact click flow).
Only a human Block verdict confirms a trail; an Allow verdict disputes
it. **Agents suggest; a human decides.**

### The six signs in the trail

Device canvas · typing cadence · mouse pattern · mule-account network ·
session time (02:14) · recovery path. The fingerprint is embedded in the
memory **text** itself, so recall still works even if metadata does not
survive a Meko round-trip. Promotions are deduplicated by fingerprint
hash.

---

## The five agents

| Agent | Job |
|---|---|
| **Signal Scout** | Device, IP, velocity signals |
| **Identity Analyst** | Credential, SIM-swap and recovery-change signals |
| **Transaction Analyst** | Payee, amount and drain pattern |
| **Case Historian** | Searches shared memory — the memory moment: "have we seen this trail before?" |
| **Risk Arbiter** | Weighs all evidence, flags contradictions instead of blindly averaging, proposes Block / Escalate / Allow |

Every agent writes findings to memory and reads shared context with
relevance scores. The human analyst gives one verdict per case run
(locked after that); the verdict confirms/disputes the trail, lands in
the decision trace, and **reweights the signals** for future cases —
that is the learning loop.

---

## How Meko is used (part by part)

AttackerTrail is designed for one governed **Meko datapack** as the
shared context layer for all five agents plus the human:

- **Memory** — agent findings start private; suspected attacker trails
  and benign clearances are promoted to shared memory
  (`memory_add`, `memory_search`, `memory_promote`). Historian recall
  uses unified `context_search` with `memory_search` fallback.
- **Knowledge** — fraud playbook docs (SIM-swap takeover, mule drain,
  benign lookalikes, fingerprinting) are retrieved and cited with
  relevance (`knowledgebase_search`). A knowledge-search failure degrades
  to a trace note, never a failed run.
- **Conversations** — each investigation and analyst verdict is saved as
  a conversation turn with reasoning (`conversation_create`,
  `conversation_add_message`).
- **Artifacts** — the exported case file (.md/.json, SHA-256) is stored
  as a datapack artifact (`artifact_put`).
- **Decision tracing** — an ordered, replayable trace of every read,
  write, promotion, contradiction and verdict: who knew what, and when.
- **Learning** — analyst verdicts reweight signals for future cases.
- **Sharing / collaboration** — five agents + human on one datapack;
  private → shared promotion is the governed sharing step, with a memory
  provenance graph showing exactly which memory was recalled and who
  wrote it.

### Run against a real Meko datapack (optional)

Demo mode needs none of this. To run the same agents on real Meko:

1. Sign up free at [cloud.mekodata.ai](https://cloud.mekodata.ai)
   (no card).
2. **Settings → API Keys → Generate API key** (shown once — copy it).
3. Create a datapack in the portal and note its ID — or skip this: with
   a key but no datapack ID, the app ensures one on startup via REST
   (reuses an existing `attackertrail` datapack or creates one).
4. Run, keeping the key in your environment only — **never commit it**:

```bash
export MEKO_API_KEY="your-key-here"
export MEKO_DATAPACK_ID="your-datapack-id"   # optional, see step 3
python3 app.py                               # header badge shows Meko mode
```

In Meko mode the client speaks MCP JSON-RPC (streamable HTTP) to
`https://mcp.mekodata.ai/mcp`, handling JSON and SSE responses and the
`Mcp-Session-Id` header. REST (`https://api.mekodata.ai/api/v1`) is used
only to ensure a datapack on startup when no ID is configured.

> **Honesty note:** the Meko client is implemented to the documented API
> and verified by mock-transport tests (exact payloads/headers, SSE
> parsing), but it has **not yet been live-tested against a real
> datapack** — that needs the project owner's free key. Demo mode never
> touches the network and cannot crash from a missing key.

**One-command live verification** (once a key exists — this is the exact
evidence to paste into the submission docs):

```bash
MEKO_API_KEY="your-key" python3 meko_live_check.py
# mode: meko  datapack: <id> (...)
# Case A Day 0 : risk=80.3 decision=block
# Case B Day 23: risk=... decision=... trail_match=6/6
# PASS: shared memory round-tripped through live Meko
```

Without a key it exits with code 2 and setup instructions; it never
prints the key.

---

## Measured results (real run, synthetic cases)

Token figures are **estimates from the actual payload strings** built at
each agent step (`ceil(chars/4)`), measured three ways so the comparison
is not a strawman:

- **Full-file baseline** — whole case file + prior findings re-sent every
  step. An *upper-bound* siloed design; the "Saved" column compares
  against this.
- **Siloed-slice** — a leaner no-memory pipeline (each agent's slice +
  prior findings). Shared memory often costs *more* tokens than this;
  its win is recall quality — catching the Day 23 link.
- **Shared-memory** — slice + top-3 retrieved memories/knowledge.

| Case | Mode | Risk | Decision | Fingerprint | Full-file* | Siloed-slice* | Shared* | Saved vs full-file* |
|---|---|---:|---|---|---:|---:|---:|---:|
| A · Day 0 | shared | 80.3 | **Block** | suspected trail promoted | 3,116 | 788 | 640 | 79.5% |
| B · Day 23 | shared | 81.4 | **Block** | **6/6 (suspected)** | 3,360 | 1,105 | 1,495 | 55.5% |
| B · Day 23 | baseline | 45.1 | Escalate (missed) | 0/6 | 2,963 | 708 | 1,373 | 53.7% |
| C · Day 24 | shared | 13.8 | **Allow** | 0/6 (cleared) | 2,742 | 605 | 1,364 | 50.3% |
| D · Day 31 | shared | 50.9 | Escalate | **3/6 (suspected)** | 3,177 | 1,023 | 1,744 | 45.1% |

\* estimated tokens, canonical order above. In demo mode the baseline
row's shared figure is a measurement-only retrieval (agents never see
it); in Meko mode baseline runs skip store searches entirely (no quota
burn). A full investigation takes ~1 ms of compute in demo mode
(deterministic scoring, no LLM call).

---

## How it maps to ContextCon judging

Full line-by-line table: [docs/COMPLIANCE.md](docs/COMPLIANCE.md).

- **Use of Meko (30%)** — memory, knowledge, conversations, artifacts,
  decision tracing, learning and sharing all used, as above. Live
  datapack test pending owner's key (stated honestly, never faked).
- **Impact (25%)** — account takeover is a costly, real fraud pattern;
  the cross-case memory gap is exactly what siloed scoring misses,
  demonstrated by the baseline run on identical data.
- **Technical execution (20%)** — zero-dependency working app, layered
  architecture, 44 tests including mock-transport Meko payload
  verification and metadata-stripped recall.
- **Innovation (15%)** — cross-case attacker fingerprint recall
  (remember the trail, not the IP), memory provenance graph,
  contradiction detection, measured token counterfactual,
  suspected → confirmed/disputed lifecycle, benign-clearance memory.
- **Presentation (10%)** — animated detective-story movie website
  (genre-4 paper poster, five agents visible from the first second),
  detective narration with captions, animated submission video, this
  README, demo script and compliance table.

**Theme 03 bullets** — *Share signals* (every agent writes/reads shared
context) · *Connect the dots* (Arbiter weighs cross-agent evidence,
flags contradictions) · *Remember past attacks* (fingerprint trails
recalled across victims 23 days later) · *Explain every decision*
(replayable trace + provenance + exportable case artifact).

---

## Architecture

```
Browser UI (static/, vanilla JS/CSS, no CDN)
        │  JSON API
app.py  (Python stdlib http.server, PORT env, default 8765)
        │
attackertrail/engine.py        orchestration · fingerprint recall ·
                               contradictions · provenance · token metrics
attackertrail/fingerprint.py   text-embedded fingerprint blocks ·
                               hash dedup · suspected/confirmed/disputed
attackertrail/agents.py        5 deterministic evidence-scoring agents
attackertrail/scenarios.py     seeded SYNTHETIC cases A/B/C/D + playbook
        │
attackertrail/context_store.py
   ├─ LocalContextStore   demo mode: in-memory mirror of a Meko datapack
   └─ MekoContextStore    real Meko: MCP JSON-RPC over HTTPS
                          (REST only to ensure a datapack on startup)
```

### API

| Endpoint | Purpose |
|---|---|
| `GET /api/health` | liveness + mode (demo/meko), no key exposed |
| `GET /api/status` | mode (demo/meko), datapack, counts, learning weights |
| `GET /api/scenarios` | seeded synthetic cases |
| `POST /api/run {scenario_id, mode: shared\|baseline}` | run an investigation |
| `GET /api/case/{id}` | full trace / provenance / metrics |
| `POST /api/verdict {case_id, decision, note}` | human verdict + learning; second verdict on a run → **409** |
| `GET /api/export/{id}?format=md\|json` | case artifact download |
| `POST /api/reset` | fresh demo memory |

---

## Honesty notes and limitations

- **All data is synthetic** — invented victims, devices, IPs
  (documentation ranges) and amounts, labelled synthetic in UI, exports
  and docs. No real bank integration, no real customers.
- **Scoring is deterministic** weighted evidence (plus learning weights
  and a modest explained adjustment when cited memory matches the case
  fingerprint/clearance), not an LLM. Deliberate: auditable,
  reproducible, zero-key.
- **Live Meko test pending** the owner's free key. The client is
  mock-tested to the documented API; demo mode mirrors the datapack
  model locally. No live Meko result is claimed anywhere.
- **Token numbers are estimates** (chars/4 of real payloads), labelled
  as such, run-order dependent. Shared memory's win is recall, not
  always fewer tokens (see measured table).
- **Trails are suspected until a human decides** (confidence 0.70;
  Block confirms at 1.00, Allow disputes at 0.20 with no score bonus).
  Partial matches escalate; genuine customers must not be falsely
  blocked — both are tested cases, not just claims.
- Baseline mode is a siloed counterfactual for *scoring*: no
  shared-memory reads influence its decisions.

---

## Links and docs

- **GitHub:** https://github.com/alfrid420/attackertrail
- **Live demo (optional extra):**
  https://muse.ai/s/attackertrail-demo-lq6xgnxfh9pxtxz/7YMKuyrtNl8GwLBby0eqFXsDqqnD3IfUU_2AwLdW098
  — browser port for quick viewing; this Python repo is canonical.
- **Demo video:** animated detective story + judge proof, 3:52, linked
  in the ContextCon submission (MP4 is not committed to git due to size;
  captions `attackertrail-demo-captions.srt`, script
  `attackertrail-demo-script.md`, notes `VIDEO-NOTES.md`, poster
  `thumbnail.png` are in this repo).
- [docs/COMPLIANCE.md](docs/COMPLIANCE.md) — line-by-line mapping to the
  official ContextCon description, with honest gaps.
- [docs/DEMO-SCRIPT.md](docs/DEMO-SCRIPT.md) — under-5-minute demo flow.
- [docs/SUBMISSION.md](docs/SUBMISSION.md) — HackerEarth submission text.
- [docs/SUBMISSION-READY.md](docs/SUBMISSION-READY.md) — submission
  checklist and schedule.
- [VERIFICATION.md](VERIFICATION.md) — verification passes and results.

## Author and license

Built by **Monu Mishra** (team **Monu Solo**) for ContextCon.
MIT License — see [LICENSE](LICENSE).

*He returned. They remembered.*

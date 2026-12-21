# Demo video script — AttackerTrail (under 5 minutes)

> **⚠️ Two different Day 23 numbers — do not mix them.** This live-click
> flow clicks **Block on Day 0 first**, which confirms the trail, so
> Day 23 scores **94.4**. The video and README canonical flow has **no
> verdict in between** (trail still suspected), so Day 23 scores
> **81.4**. Both are correct for their click order; say which flow you
> are showing.

Target runtime <5:00. Final video: animated multi-character detective story (genre-4 paper poster, continuous motion, detective voice A) followed by judge proof. This script is the live-click equivalent at 1080p.
Before recording: `python3 app.py`, open http://127.0.0.1:8765,
click **Reset**. (If Meko key is connected, the badge will show
the real datapack — say so; otherwise say "demo mode mirrors the datapack
locally, same code path switches to Meko with two env vars".)

**Numbers below are from literally running this exact click flow**
(reset → A shared → Block verdict on A → B shared → B baseline → C shared →
D shared → export), re-measured 2026-12-19 fix pass via the HTTP API. They
differ from the README canonical table, which has *no* verdict between A
and B (there the trail is still suspected and B scores 81.4). Risk/token
figures are run-order dependent — follow the clicks in order and the
numbers on screen will match the narration.

| Time | On screen / exact clicks | Say |
|---|---|---|
| 0:00–0:38 | Genre-4 first screen: “He returned. They remembered.” Bank, attacker, five agents, shared-memory orb, orange trail. Story auto-plays; tap **🔊 Play with voice** for detective storytelling narration A (37.9s), captions shown. Point at synthetic-data label. | Detective script in audio-samples/storytelling-script.md. |
| 0:25–1:05 | Open **Try a single case**, select **Day 0 · First attack**, mode **With memory**, click **Run this case**. Big BLOCK result appears; open **Details for judges** briefly to show agent cards lighting up. | "Day 0: SIM swap, password reset, recovery email changed, drain to a new mule payee. Signal Scout, Identity, Transaction agents each write findings to memory. The Arbiter recommends block — risk 80 out of 100 — and promotes the attacker fingerprint from private to shared memory as a *suspected* trail: device, typing cadence, mouse pattern, mule network, timing. Suspected, not confirmed — the system doesn't convict on its own say-so." |
| 1:05–1:25 | Click **Block** (under "Your decision"), type note "Confirmed ATO". Point at verdict result line. | "The human makes the final call — one verdict per case, locked. That Block verdict confirms the suspected trail, goes into the decision trace, and teaches the system: it reweights the signals that fired." |
| 1:25–2:10 | Select **Day 23 · Attacker returns** (With memory), **Run this case**. Pause on the big BLOCK, the 6/6 trail dots, then open **Details for judges** for the Historian card + provenance graph. | "Day 23. Different victim, different IP, smaller probe transfer. The session agents score this only moderately — 63 to 74, including a small explained bump from the cited trail memory. But the Case Historian searches shared memory — unified context search — and recognises the attacker: fingerprint matches six of six fields from Day 0, confirmed trail. Risk 94 — blocked before payout. The provenance graph shows exactly which memory was recalled and who wrote it." |
| 2:10–2:40 | Switch mode to **Without memory**, run **Day 23** again. | "Same case, siloed agents with no shared-memory reads. The link is invisible: risk 45.1, escalate only, money at risk. Shared memory is the difference. On context size: about 60% fewer tokens than re-sending the full case file every step, measured from the actual payloads — and we also report a leaner siloed comparison in the export, because memory's real win is recall, not token savings." |
| 2:40–3:05 | Mode back to **With memory**, select **Day 24 · Benign lookalike**, run. | "Memory must also know when NOT to block. Day 24: travelling customer, new city, large transfer — scary surface signals. But it's her own four-year-old device, biometrics pass, money to her own account. The agents flag the contradiction, resolve it, allow at risk 15 — and remember the clearance so she isn't re-flagged." |
| 3:05–3:30 | Select **Day 31 · Partial match (3/6)** (With memory), run. Pause on the 3/6 trail dots. | "Day 31: new device, new mule cluster — but typing cadence, mouse pattern and the 02:14 session repeat the trail. Only three of six fields match, so memory escalates to a human at risk 56 instead of convicting on partial evidence. Proportionality is part of remembering well." |
| 3:30–3:55 | Open **Details for judges**, scroll the step-by-step trace + click **Export .md** (show file briefly). | "Every step is a replayable decision trace — who knew what, when — exportable as a case artifact. Memory, knowledge, conversations, artifacts, decision tracing, learning: every part of Meko context, one datapack, five agents and a human. AttackerTrail: remember the attacker." |

## Exact numbers for this literal flow (re-measured 2026-12-19, curl/API)

Token figures are estimates (ceil(chars/4) of actual constructed payloads).
Full-file baseline = whole case file re-sent every step (upper-bound
siloed design); siloed-slice = leaner slice + prior findings.

| Step | Risk | Rec. | Fingerprint | Full-file → shared tokens | Saved vs full-file | Siloed-slice tokens |
|---|---|---|---|---|---|---|
| A shared | 80.3 | Block | — (suspected trail promoted) | 3,116 → 640 | 79.5% | 788 |
| Verdict Block on A | — | — | suspected → **confirmed** | — | — | — |
| B shared | 94.4 | Block | 6/6 from case-a (confirmed) | 3,335 → 1,344 | 59.7% | 1,081 |
| B baseline | 47.8 | Escalate | 0/6 (link missed) | 2,963 → 1,247 | 57.9% | 708 |
| C shared | 15.1 | Allow | 0/6 (cleared) | 2,742 → 1,238 | 54.9% | 605 |
| D shared | 56.4 | Escalate | 3/6 from case-a (confirmed) | 3,177 → 1,617 | 49.1% | 1,023 |

Note: this table's B-baseline 47.8 is the verdict-first order
(learning weights from the Block verdict on A); the canonical
no-verdict baseline in README/video is 45.1. Both are correct for
their flow — do not mix them in one take.

## Recording checklist
- [ ] Fresh Reset before take; Day 0 must run before Day 23; click Block
      on A before B (numbers above assume exactly that order).
- [ ] Say "synthetic data" and the token-estimate method out loud (honesty).
- [ ] If live Meko mode: show the datapack badge; never show the API key.
      Note baseline runs skip store searches in Meko mode (no quota burn),
      so its shared-token counterfactual shows as not measured there.
- [ ] Keep under 5:00 (ContextCon limit); export 1080p MP4.

# Draft HackerEarth submission — AttackerTrail

> Submission-ready text. Monu pre-authorized ContextCon submission on
> 2026-12-20 (submit on time without asking again, this entry only).
> Scheduled submission 16 Jan 2027 10:00 AM IST (day before submission date), fallback check 17 Jan 2027 10:00 AM IST,
> deadline 17 Jan 2027 11:59 PM PT. Verify GitHub/video links live
> before submitting; never invent a link or live-Meko claim.
> Deadline: 17 Jan 2027, 11:59 PM PT. Theme: 03 Agentic fraud detection.

## Title
AttackerTrail — Remember the Attacker

## Tagline
Five fraud agents, one shared memory: when the attacker returns weeks later
against a different victim, the team recognises the trail and stops the
takeover before money moves.

## Theme
03 · Agentic fraud detection — "Remember the Attacker"
(share signals · connect the dots · remember past attacks · explain every decision)

## Description
Account takeover leaves a trail — but siloed fraud tools score each session
in isolation, so when an attacker returns 23 days later with a new IP
against a new victim, nobody connects the dots.

AttackerTrail is a team of five fraud-investigation agents (Signal Scout,
Identity Analyst, Transaction Analyst, Case Historian, Risk Arbiter) sharing
one governed Meko datapack. On Day 0 they investigate a SIM-swap takeover,
block the drain, and promote the attacker fingerprint — device canvas,
typing cadence, mouse pattern, session timing, mule network, recovery path —
from private to shared memory as a *suspected* trail — only a human Block
verdict confirms it, an Allow verdict disputes it, and promotions are
deduplicated by fingerprint hash. On Day 23, against a different victim,
the Case Historian recalls that fingerprint (6/6 fields, parsed from the
memory text so metadata round-trip loss cannot break recall) and the
takeover is blocked before payout, even though the session alone looks
only moderately risky. A baseline mode with siloed agents runs the
identical case and misses the link, proving the value of shared memory on
the same data. A benign lookalike case (travelling customer, large
self-transfer) shows the other side: memory plus identity evidence clears
her instead of blocking, and the clearance itself is remembered. A
partial-trail case (Day 31, 3/6 fields) escalates to a human instead of
convicting on partial evidence.

Every decision is explainable: a replayable decision trace records who wrote
and read each memory (with relevance scores), which playbook docs were
cited, which contradictions the Arbiter resolved, and the human analyst's
final verdict — which also teaches the system by reweighting the signals
that fired. The case file exports as a versioned artifact.

The app runs with zero installs (Python 3.10+ standard library only) in a
demo mode that mirrors the Meko datapack model locally with synthetic data,
and switches to a real Meko datapack (MCP; REST only to ensure a datapack
on startup) when MEKO_API_KEY and
MEKO_DATAPACK_ID are set.

## How Meko is used (part by part)
- **Memory**: agent findings are written private; suspected attacker
  trails (confirmed/disputed by human verdict) and benign clearances are
  promoted to shared memory, deduplicated by fingerprint hash
  (`memory_add`, `memory_search`, `memory_promote`; Historian recall via
  `context_search` with `memory_search` fallback, fingerprint parsed from
  memory text).
- **Knowledge**: fraud playbook docs (SIM-swap ATO, mule drain pattern,
  benign lookalikes, fingerprinting) retrieved and cited with relevance
  (`knowledgebase_search`).
- **Conversations**: each investigation and analyst verdict is a saved
  conversation turn with reasoning (`conversation_create`,
  `conversation_add_message`).
- **Artifacts**: exported case files stored as datapack artifacts with
  SHA-256 (`artifact_put`; REST helpers are utility/fallback only, REST
  itself is used for datapack ensure-on-startup).
- **Decision tracing**: ordered trace of every read/write/promote/
  contradiction/verdict, replayable in the UI and export.
- **Learning**: analyst verdicts reweight signals for future cases.
- **Sharing/collaboration**: 5 agents + human on one datapack, private→
  shared promotion as the governed sharing step, full provenance.

## Measured metrics (seeded synthetic story, real run 2026-12-19, fix pass)
Canonical order: reset → A shared → B shared → B baseline → C shared →
D shared, no human verdicts in between (Case B trail still *suspected*;
with a Block verdict on A first, B scores 94.4 confirmed — see demo
script). Token figures are estimates from actual constructed payload
strings (ceil(chars/4)) and are run-order dependent. The full-file
baseline (whole case file re-sent each step) is an upper-bound siloed
design; a leaner siloed-slice pipeline is also measured (A 788 · B shared
1,105 · B baseline 708 · C 605 · D 1,023 tokens) — shared memory can cost
more than that; its win is recall quality.

| Case | Mode | Risk | Decision | Fingerprint | Tokens full-file→shared | Saved vs full-file |
|---|---|---|---|---|---|---|
| A Day 0 | shared | 80.3 | Block | suspected trail promoted | 3,116 → 640 | 79.5% |
| B Day 23 | shared | 81.4 | Block | 6/6 recalled (suspected) | 3,360 → 1,495 | 55.5% |
| B Day 23 | baseline | 45.1 | Escalate (missed) | 0/6 | 2,963 → 1,373 | 53.7% |
| C Day 24 benign | shared | 13.8 | Allow | cleared | 2,742 → 1,364 | 50.3% |
| D Day 31 partial | shared | 50.9 | Escalate | 3/6 recalled (suspected) | 3,177 → 1,744 | 45.1% |

Live-Meko metrics: pending owner's free key at package time — refresh
this section only with a real live run; otherwise submit with the honest
demo-mode statement below.

## Links
- GitHub repo: https://github.com/alfrid420/attackertrail
  (verify public + current before submitting)
- Demo video (<5 min): attackertrail-demo-video.mp4 in repo — animated
  multi-character detective story (genre-4, detective voice A, burned
  captions) + judge proof. Upload/host per HackerEarth form and paste
  the verified working link here at submission time.
- Live demo (optional extra, not an official deliverable): browser demo
  port shared with monu's approval —
  https://muse.ai/s/attackertrail-demo-lq6xgnxfh9pxtxz/7YMKuyrtNl8GwLBby0eqFXsDqqnD3IfUU_2AwLdW098
  This is a browser port for quick viewing; the Python repo in this tree
  is the canonical implementation (`python3 app.py`, no key needed for
  demo mode). Note 2026-12-19 evening: a text-fetch check of that URL was
  blocked by the fetch tool (`control_plane_destination_blocked`), so
  public opening/interactivity was **not** re-verified in that pass — do a
  live-browser click check before relying on it in the submission form.
- Official source re-checked 2026-12-19:
  https://www.hackerearth.com/lp/challenges/contextcon — deliverables
  (recorded demo <5 min; public GitHub repo with setup; documentation
  optional), deadline 17 Jan 2027 11:59 PM PT, Theme 03, judging weights
  and "Every project must use Meko as its context layer" all match this
  draft. Full theme-brief text (interactive modal) and the HackerEarth
  submission-form fields (login-walled) remain unverified.

## Honesty notes
All cases are synthetic. Scoring is deterministic weighted evidence (no LLM
key required) for auditability, plus a modest explained adjustment when
cited memory matches the case fingerprint/clearance. Demo mode mirrors the
Meko context model locally; Meko mode uses the real MCP client (REST only
for datapack ensure-on-startup). Baseline mode in Meko mode skips store
searches entirely (no quota burn).
Live Meko status at package time: client mock-tested to documented
API, live datapack test pending owner's free key. Confirm/update this
line truthfully at submission time.

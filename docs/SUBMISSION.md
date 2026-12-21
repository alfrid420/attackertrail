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
**He attacked on Day 0. He returned on Day 23. Five agents remembered
his trail — 6 of 6 signs — and blocked him before payout.**

Account takeover leaves a trail — but siloed fraud tools score each session
in isolation, so when an attacker returns 23 days later with a new IP
against a new victim, nobody connects the dots.

AttackerTrail is a team of five fraud-investigation agents (Signal Scout,
Identity Analyst, Transaction Analyst, Case Historian, Risk Arbiter) sharing
one shared Meko datapack. On Day 0 they investigate a SIM-swap takeover,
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
  (`knowledgebase_search`). Honest status: playbook docs stored as
  datapack artifacts are not by themselves searchable in Meko; the
  knowledge-upload path is live-verified on Meko Cloud and local Meko
  (21 Dec 2026, `docs/meko-cloud-evidence.json`).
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
  shared promotion as the sharing step, full provenance. Roles are
  enforced in code (`attackertrail/governance.py`): contributor agents
  cannot write shared memory or promote, only the Risk Arbiter promotes,
  only the human analyst verdicts. Honest limit: enforcement is
  application-level mirroring Meko roles; Meko calls still run under a
  single owner API key, so it is not yet Meko multi-member access
  control.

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

Live-Meko metrics: Meko Cloud PASS 21 Dec 2026 (see evidence) — refresh
this section only with a real live run; otherwise submit with the honest
demo-mode statement below.

## Links
- GitHub repo: https://github.com/alfrid420/attackertrail
  (verify public + current before submitting)
- Demo video (<5 min): FINAL v3 hybrid 3:11 (`attackertrail-demo-video-FINAL-v3.mp4`, no narration after 2:39) — cute-agent animated
  detective story (five distinct fuzzy agents + hooded thief, burned
  captions) + 26 s real screen-recording proof of the actual website
  (Day 0 BLOCK 80.3, Day 23 BLOCKED 81.4 6/6, Day 24 ALLOW 13.8).
  The MP4 is **not in the GitHub repo** (gitignored for size); it must be
  hosted/uploaded and the verified working link pasted here at
  submission time. https://www.youtube.com/watch?v=WTw_5s3OKG8 (unlisted, verified 21 Dec 2026)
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
Live Meko status: live-verified 21 Dec 2026 on Meko Cloud (YugabyteDB-backed, all checks PASS; evidence `docs/meko-cloud-evidence.json`) and local open-source Meko (SQLite; `docs/meko-live-evidence.json`). Confirm/update this line truthfully at
submission time.

## Impact framing (no invented numbers)

- **Who it helps:** the *second* victim — the person attacked when a
  known attacker returns against a new account — and the fraud analyst
  who must decide before payout. The first attack is where the trail is
  learned; the repeat attack is where memory pays off.
- **The moment:** at login/transfer time on the return visit, before
  money moves — when the session alone looks only moderately risky.
- **Mechanism:** five agents share one memory, so a fingerprint learned
  in one case (device, typing, mouse, timing, mule network, recovery
  path) can be recalled in a later case against a different victim.
- **Burden:** someone must run the memory well — review suspected
  trails, confirm or dispute them, handle customer disputes, and pay
  the step-up verification cost when a match is only partial. Memory
  that nobody governs becomes a blocklist nobody trusts.
- **Harm if wrong:** a false match can delay or block a real customer
  (the travelling-customer case exists to test exactly this), and a
  stored behavioural fingerprint is personal data about a person, with
  real privacy weight (see Limitations).
- **Base rate, honestly:** these are seeded synthetic cases. They prove
  the mechanism on identical data (with memory 81.4 blocked, without
  memory 45.1 missed); they cannot estimate how often attackers repeat,
  or a real false-positive rate. Real impact depends on that repeat
  rate, which only a bank's own data could measure. No external
  statistics are claimed here.
- **Safeguards in the design:** trails start *suspected*, only a human
  verdict confirms or disputes them, partial matches escalate instead
  of convicting, benign clearances are remembered too, and every
  decision has a replayable trace.
- **Deployment shape (production, beyond this demo):** suspected or
  partial matches should trigger **step-up verification** (extra
  identity checks, analyst review), not an automatic block.
  Auto-blocking should be reserved for **confirmed** trails with a
  human decision behind them. The demo's Block recommendation on a
  suspected trail is a recommendation to a human, who makes the final
  call.

## Limitations

- **Synthetic data only.** Invented victims, devices and amounts; no
  real bank integration and no measured real-world accuracy.
- **Exact-match brittleness.** Fingerprint fields match exactly or not
  at all. An attacker who changes device, typing rhythm or timing
  breaks fields one by one; there is no fuzzy/similarity matching yet.
- **Equal weighting, no decay.** The six signs count equally, and a
  trail does not fade with age. A real system would weight stronger
  signs more and expire or re-review old trails.
- **The score is not a probability.** Risk 81.4 is a deterministic
  weighted-evidence score for ranking and explanation — not an 81.4%
  chance of fraud, and not calibrated on real outcomes.
- **Single-bank datapack.** Memory lives in one institution's datapack.
  An attacker who moves to a different bank starts with a clean trail
  there; cross-bank sharing would need consent, governance and law
  that this project does not attempt.
- **Privacy.** A behavioural fingerprint (typing cadence, mouse
  pattern, device, timing) is personal data. Production use needs a
  lawful basis, short retention, deletion on dispute/expiry, access
  control, and a way for a wrongly flagged customer to see and
  challenge what is stored. The demo stores only synthetic trails.
- **Live Meko Cloud verification PASS** 21 Dec 2026 (see Honesty
  notes); demo mode mirrors the datapack model locally.

## AI-assistance disclosure

Built with AI assistance (approved by Monu Mishra, 21 Dec 2026); all data is synthetic and
scoring is deterministic and reproducible.

# AttackerTrail — Judge Review (self-test, 20 Dec 2026)

Tested as a judge would: fresh copy in a clean directory, README followed
literally, zero installs.

## What was checked

- `python3 -m unittest discover -s tests` → **44/44 pass**.
- `PORT=8877 python3 app.py`, home page 200, headline present,
  detective narration MP3 served (200, 627,428 bytes).
- Canonical API flow reset → A shared → B shared → B baseline →
  C shared → D shared → **80.3 Block · 81.4 Block · 45.1 Escalate ·
  13.8 Allow · 50.9 Escalate**, exact.
- `node --check static/app.js` → OK. No secrets in tree (scan clean;
  `.env` gitignored, `.env.example` has no values).
- Genre-4 movie UI: five agents + attacker + bank + shared memory
  visible first second, detective voice A locked, captions synced,
  full judge details below the story.
- Animated submission video: multi-character, continuous motion,
  detective storytelling, burned captions — see `VIDEO-NOTES.md` for
  final duration/resolution verification.

## Scores (honest, today)

| Criterion | Weight | Score | Why |
|---|---:|---:|---|
| Use of Meko | 30 | 19 | All context parts designed + mock-tested; **live datapack run pending owner's key** is the biggest deduction. |
| Impact | 25 | 21 | Real ATO problem, baseline-vs-memory proof on identical data, false-positive + partial-match cases. Synthetic data caps it. |
| Technical | 20 | 17 | Zero-dependency, layered, 44 tests, provenance/trace/export. Deterministic scoring, no real bank integration. |
| Innovation | 15 | 12 | Fingerprint recall across victims, suspected/confirmed/disputed lifecycle, contradiction detection, token counterfactual. Fingerprinting itself is known. |
| Presentation | 10 | 9 | Animated detective movie + video, simple English, honest metrics, detailed README. |
| **Total** | **100** | **78** | Competitive. With live Meko test + public GitHub + verified video link, ~85. |

## Remaining to reach ~85

1. Live Meko run with monu's free key (secure entry), refresh metrics.
2. Public GitHub repo verified open (push authorized; auth may be needed).
3. Video link verified opening from the submission form.
4. HackerEarth form fields checked live at scheduled submission
   (16 Jan 2027, fallback 17 Jan; deadline 17 Jan 11:59 PM PT).

## Improvement pass — 21 Dec 2026

Judge audit ranked: (1) live Meko run — biggest gap, needs owner's key;
(2) public GitHub — needs owner's secure sign-in; (3) judge-proofing /
robustness; (4) doc consistency. Items 3–4 done now, without touching
engine scores:

- Server hardening: engine access serialized (concurrent clicks/resets
  cannot interleave), JSON body must be an object, 64 KB body cap,
  invalid/oversized bodies return clean 400 (not 500), security headers
  (`nosniff`, `no-referrer`, `SAMEORIGIN`), `GET/HEAD /api/health`.
- `meko_live_check.py`: one command runs Case A → Case B against a real
  datapack and PASS/FAILs on trail recall; no-key path exits 2 with
  setup steps and never prints the key. This turns the pending live
  Meko test into a 2-minute evidence step once the key exists.
- README: 60-second judge verification path, health endpoint, live-check
  command. Docs schedule corrected to 16 Jan submission / 17 Jan
  fallback; site link wording no longer implies GitHub/video are
  already public/in-repo. Keyboard `:focus-visible` outline added.
- Tests 38 → **44**, all passing, including fresh-copy run and canonical
  API flow exact: 80.3 / 81.4 6/6 / 45.1 / 13.8 / 50.9 3/6.

Revised honest score: Technical 17 → 18, **total 78 → 79/100 today**;
~86 with live Meko + public GitHub + verified video link. Meko score
unchanged until a real datapack run is evidenced — readiness is not a
live integration and is not claimed as one.

## Independent specialist audit — 21 Dec 2026 (later same day)

Independent specialist audits re-scored the package honestly at
**~76/100** before this improvement round — lower than the 79 above,
which was our own estimate. Breakdown: Use of Meko **19/30** · Impact
**20/25** · Technical **17.5/20** · Innovation **12/15** ·
Presentation **7.6/10** (total 76.1). The audits also flagged stale
doc claims (video "in repo", test counts, knowledge-search and
governance wording, video frame collisions, mobile/caption
overclaims), fixed in the 21 Dec docs pass. History above is kept
date-stamped as written; this audit is the more honest baseline.

## Post-improvement score — 21 Dec 2026 (same day, after fixes)

Five specialist audits re-scored the project at ~76.1 before this
round. Fixes landed and verified: real local open-source Meko live
run PASS (evidence `docs/meko-live-evidence.json`; B recalled 6/6
across a process restart, blocked 78.2 in Meko mode), synthetic
cohort evaluation (2,700 trials, `docs/EVALUATION.md`), technical
hardening (honest sign chips, CSRF/host guards, lock fix, CSP,
gzip/Range/ETag, a11y), presentation fixes (mobile scene-first,
caption/mute, step-gated markers, README hero + judge check), stale
claims corrected. Tests **106/106** after Cloud contract fixes, canonical demo scores exact. Meko Cloud all-check PASS 21 Dec 2026 (`docs/meko-cloud-evidence.json`).

| Criterion | Weight | Score | Why |
|---|---:|---:|---|
| Use of Meko | 30 | 27.0 | Live-verified on Meko Cloud (YugabyteDB-backed, all checks PASS 21 Dec 2026, `docs/meko-cloud-evidence.json`) incl. Day 23 recall 6/6 block, knowledge upload/search, promotion, artifact round-trip; also local Meko. Multi-member governance not yet demonstrated. |
| Impact | 25 | 22 | Cohort ablation + burden/harm/base-rate account. Synthetic only caps it. |
| Technical | 20 | 19 | 106 tests, hardened server, honest UI, live Cloud contract fixes. Device pass remains. |
| Innovation | 15 | 13.5 | Lifecycle/clearance/counterfactual + measured drift/evasion/poisoning. Exact-match fingerprint caps it. |
| Presentation | 10 | 9.0 | Web/README fixed; video visuals patched 21 Dec (option A, voice A kept) and frame-verified. Voice change at 0:38 remains. |
| **Total** | **100** | **90.5** | Meko Cloud verified 21 Dec 2026; GitHub repo public (https://github.com/alfrid420/attackertrail); video visuals patched incl. Cloud honesty line. Remaining: hosted video link only. An honest 100 would need real data/users and multi-member collaboration as a headline feature — not claimable by the deadline. |

## Video visual patch — 21 Dec 2026 (option A)

Monu chose option A ("Fix it then"): keep detective voice A opening exactly,
patch visuals only, no re-record, no shortening. Animation re-rendered in the
same genre-4 style with safe-zone layout; original audio stream-copied
(decoded samples identical, lag 0, mean -17.5 dB, max -1.1 dB). Fixed:
opening label occlusion, Day 24 heading clipping, sign-chip/bank overlap,
score-card obstruction, shared-context label collisions, end-card URL size,
honesty line behind characters, BLOCKED label occlusion. Frames inspected at
3/12/24/28/36/50/85/112/140/160/178/205/228 s; captions in reserved bottom
band, SRT unchanged (46 cues). Master 232.500 s, 1920x1080, 24 fps,
23,964,744 bytes; upload copy 14,926,910 bytes CRF 26 faststart; thumbnail
regenerated from patched opening. On-screen Meko line first updated to
local live-verified / Cloud pending, then later the same day (after the
Meko Cloud all-check PASS) to "Meko Cloud live-verified" in the
shared-context scene and end card — text lines only, audio stream-copied
identical, duration/captions/SRT unchanged, frames re-inspected at
3/160/202/205/215/218/228/231 s. Master 24,962,895 bytes; upload copy
15,924,691 bytes. Presentation 8.7 → 9.0. Combined honest total with
Meko Cloud verified and GitHub public: **90.5/100** (27.0 + 22 + 19 +
13.5 + 9.0). Remaining: hosted video link only. Remaining presentation
deduction: narration voice changes at ~0:38 (different synthesized voice,
not claimed identical).

## Video v2 rebuild — 21 Dec 2026 (evening, monu feedback)

Monu rated v1 "decent, not too great": 2D cartoonic, voice changed
after the opening, end card unnecessary. V2 rebuilt: single detective
voice throughout (acoustically closest to voice A; identity not
claimed, consistency guaranteed), 3D low-poly animation with moving
camera/depth/shadows, simpler 358-word script, 2:45 duration, no end
card and no Muse name, closing frame AttackerTrail + GitHub URL +
`python3 app.py`. Requirements checklist in `VIDEO-NOTES.md` — demo
<5 min and all story/Meko/evidence beats covered; hosting link still
to verify at submission. Presentation 9.0 → **9.2** (voice-change and
end-card deductions removed; low-poly style is still stylized, not
photoreal). Combined honest total: **90.7/100** (27.0 + 22 + 19 +
13.5 + 9.2).

## Win-maximization round — 21 Dec 2026 (night)

Facts for re-score: enforced role governance in code (contributors cannot
share/promote, arbiter-only promotion, human-only verdict/feedback, viewer
read-only; application-level mirroring Meko roles, still one owner key —
not multi-member Meko access control); `judge_check.py` one-command
verification; tests 111/111; mobile de-crowd; FINAL v3 video (3:11,
animated story + real proof, repetition fixed, confirmed by monu) with
42-cue SRT; stale requirement/docs claims corrected. Canonical scores
unchanged. Remaining: hosted video link, GitHub push of latest commits,
public demo link refresh (monu approval), HackerEarth form/declarations,
AI-disclosure approval, synthetic-data cap.

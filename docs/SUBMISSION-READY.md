# AttackerTrail — Submission-Ready Checklist (ContextCon)

Updated: 21 Dec 2026 (IST).

**Authorization:** Monu pre-authorized this ContextCon submission on
2026-12-20 — *"when the submission date comes, you submit it on time
without even asking me. Everything."* This applies to this AttackerTrail
entry only, not other hackathons.

**Deadline:** 17 Jan 2027, 11:59 PM PT (= 18 Jan 2027, 1:29 PM IST).
**Scheduled submission:** Sat 16 Jan 2027, 10:00 AM IST
(job `contextcon-attackertrail-submit`, goal-owned by Win a hackathon).
**Fallback check:** Sun 17 Jan 2027, 10:00 AM IST
(job `contextcon-attackertrail-submit-fallback`, check-first, never
double-submit).

**Runbook summary:** check for an existing submission first
(**never double-submit**) → re-run the full test suite + canonical flow
→ verify GitHub public/current and the hosted video link opens (<5:00)
→ record every HackerEarth form field → fill from
`docs/SUBMISSION.md` with the true live-Meko status → submit
(pre-authorized) → capture receipt/ID/timestamp and report to monu.
Full steps below.

**Status 21 Dec 2026:** Meko Cloud live-verified (all checks PASS);
GitHub repo public and pushed (https://github.com/alfrid420/attackertrail);
FINAL v3 hybrid video 3:11 (animated story + real proof, repetition
fixed/confirmed); enforced role governance + judge_check.py; tests
111/111; honest rating **91.5/100 local package** (~88 as-judged until
links/push catch up). **Remaining:** YouTube unlisted video hosting/link (approved 21 Dec 2026,
pending browser upload), HackerEarth form/declarations —
see dated checklist at the end of this file.

## Package (all in this repo)

- [x] Website movie: genre-4 paper poster, "He returned. They
  remembered.", five agents + attacker + bank + shared memory,
  ~30s muted auto story (~38s with voice), full judge details below.
  Mobile layout reordered scene-first (code-verified; device
  screenshot check pending).
- [x] Final narration: detective storytelling voice A
  (`static/storytelling-a-detective.mp3`, 37.9s), captions shown
  (timing spot-checked), no placeholder voice.
- [x] Engine unchanged: canonical scores A 80.3 Block · B 81.4 Block
  6/6 · baseline 45.1 Escalate · C 13.8 Allow · D 50.9 Escalate 3/6.
- [x] Tests: **111/111** — `python3 -m unittest discover -s tests -v` (no network, no key).
- [x] Live Meko Cloud verified 21 Dec 2026: all checks PASS (Day 0 80.3 block → Day 23 78.2 block 6/6 from case-a, baseline 45.1, benign 13.8 allow, playbook search + artifact round-trip), evidence `docs/meko-cloud-evidence.json`. Local OSS also PASS, `docs/meko-live-evidence.json`.
- [x] README: detailed, simple install/run/test/Meko guide.
- [x] Submission text: `docs/SUBMISSION.md` (copy into HackerEarth form,
  update live-Meko line + final video link truthfully).
- [x] Compliance: `docs/COMPLIANCE.md` line-by-line vs official page.
- [x] Demo script: `docs/DEMO-SCRIPT.md`.
- [x] Animated submission video: `attackertrail-demo-video.mp4`
  (multi-character, continuous motion, detective storytelling, burned
  captions, <5 min; MP4 gitignored, **not in repo** — host/upload and
  verify the link) + `attackertrail-demo-captions.srt` +
  `attackertrail-demo-script.md` + `VIDEO-NOTES.md` + thumbnail.
  Verify duration/resolution/audio/captions before submitting.
  Frame audit 21 Dec found visual collisions; **visual patch done same day
  (option A — voice A opening kept exactly, visuals only)**, frame-verified
  at 13 timestamps; on-screen honesty line later updated to "Meko Cloud
  live-verified" (shared-context scene + end card, frames re-inspected),
  master 23.8 MiB / upload copy 15.2 MiB (see `VIDEO-NOTES.md`).
  Narration voice still changes at ~0:38 (documented, not claimed
  identical).
- [x] Live demo (optional extra):
  https://muse.ai/s/attackertrail-demo-lq6xgnxfh9pxtxz/7YMKuyrtNl8GwLBby0eqFXsDqqnD3IfUU_2AwLdW098
  — verify it opens/runs in a live browser before citing it; the Python
  repo is canonical and no live link is officially required.

## Blockers only monu can clear (surface early, do not fake)

1. ~~GitHub secure access~~ — **done 21 Dec 2026**: repo public and
   pushed, https://github.com/alfrid420/attackertrail. Re-verify public/
   current/README at submission.
2. ~~Meko free API key~~ — **done 21 Dec 2026**: key via secure entry,
   Meko Cloud live check all PASS (`docs/meko-cloud-evidence.json`).
3. **HackerEarth personal declarations** — if the form requires a
   declaration only monu can make, stop and surface the exact text
   immediately (this is the one exception to no-asking).
4. **Video hosting/link** — the MP4 is gitignored and not in the repo,
   so it must be hosted/uploaded (external host only if monu authorizes
   that account) and the final link verified opening, playing, <5:00,
   captions present, before it goes in the form.

## Submission runbook (16 Jan job, fallback 17 Jan)

1. Check first for an existing submission/receipt (HackerEarth state,
   goal timeline, goal `hidden_files/` receipts). If already submitted,
   verify and report the existing receipt only. **Never double-submit.**
2. Re-run the full test suite (`python3 -m unittest discover -s tests -v`) and canonical API flow; confirm exact scores.
3. Verify GitHub repo public + current + README renders; verify video
   file/link opens, plays, is <5:00, captions present.
4. Open https://www.hackerearth.com/lp/challenges/contextcon , sign in
   as monu via secure flow if needed, record every required form field.
5. Fill the form from `docs/SUBMISSION.md`: Theme 03, title, tagline,
   description, Meko usage, measured metrics, GitHub URL, video link,
   live demo link (only if verified opening).
6. Update the live-Meko honesty line to the true status at that moment.
7. Submit without asking monu again (pre-authorized), unless a personal
   declaration blocker above appears.
8. Capture confirmation/receipt/screenshot, submission ID and timestamp;
   save bookkeeping in goal `hidden_files/`; log goal timeline; report
   receipt + GitHub URL + video link + IST/PT timestamp to monu.

## Honesty rules

- Synthetic data, deterministic scoring, token estimates (chars/4,
  run-order dependent) — stated everywhere.
- Day 0 is Block 80.3: attacker *reaches* for the money; never claim a
  successful payout.
- No invented links, metrics, Meko live results, or eligibility claims.
- Do not touch Road Safety/HelmetCheck, Internshala, or KiranaMitra.

## Overnight verification 20 Dec 2026 (monu asleep, video first)
- Video verified first: 3:52.50, 1920x1080, animated multi-character
  detective story, burned captions + .srt, upload copy 34 MiB faststart.
- Fresh-copy judge test re-run: 44/44 tests, home 200, narration served,
  canonical API 80.3/81.4/45.1/13.8/50.9 exact.
- Local git repo initialized and committed (main, origin
  https://github.com/alfrid420/attackertrail.git, videos gitignored).
  Push attempted: blocked — GitHub not signed in on this machine
  (`gh auth status`: not logged in). Monu secure GitHub sign-in is the
  one step needed; then `git push -u origin main` and verify public.
- Submission jobs already scheduled earlier than "a day before" for
  safety: primary 16 Jan 2027 10:00 AM IST, fallback 17 Jan 2027
  10:00 AM IST, deadline 17 Jan 2027 11:59 PM PT. Never double-submit.

## Improvement pass — 21 Dec 2026
- [x] Server hardening + `/api/health` + input validation (400s, body cap, lock, security headers).
- [x] `meko_live_check.py` ready: `MEKO_API_KEY=... python3 meko_live_check.py` → paste PASS lines here + JUDGE-REVIEW after live run.
- [x] Tests 44/44 at that pass, fresh-copy verified, canonical scores exact. (Suite has since grown to 111/111; see above.)
- [x] GitHub public/pushed and Meko Cloud live-verified, both 21 Dec 2026. Hosted video link done 21 Dec 2026: https://www.youtube.com/watch?v=WTw_5s3OKG8 (unlisted).

## Win-maximization round — 21 Dec 2026 (night, monu: "keep improving, I really want to win")

Implemented (safe, no engine-score change; canonical scores re-verified
80.3 / 81.4 6-6 / baseline 45.1 / 13.8 / 50.9 3-6):
- **Enforced role governance** (`attackertrail/governance.py`): contributor
  agents cannot write shared memory or promote; only Risk Arbiter
  (maintainer) promotes; only human analyst (owner) verdicts/feedback;
  viewer cannot write. Enforced in local + Meko stores before any network
  call. Honest limit: application-level, mirroring Meko roles; still one
  owner API key, not Meko multi-member access control.
- **`python3 judge_check.py`** one-command verification (scores, governance
  denial, live-Meko evidence files; no network/key).
- Tests **111/111** (5 new governance tests).
- Mobile de-crowd CSS (small labels/day markers hidden on phones).
- FINAL v3 captions file `attackertrail-FINAL-v3-captions.srt` (42 cues;
  narration ends 2:39, proof captions descriptive). Video FINAL v3
  repetition fix confirmed by monu 21 Dec night.
- Stale docs corrected (REQUIREMENTS, MEKO-DATAPACK live status, README).

### Remaining checklist with dates (nothing submit/upload/share without monu approval except pre-authorized 16 Jan submission)
- [x] **21 Dec 2026 23:43 IST:** monu approved all four — video host
  YouTube unlisted, AI-assistance disclosure line approved in
  `docs/SUBMISSION.md`, re-sharing updated public demo link approved,
  GitHub key access for pushing latest commits approved.
- [x] **21 Dec 2026:** latest commits pushed to GitHub and verified public/
  current (commit 3db3beb); updated public demo link re-shared with monu
  approval (same URL, now serving new characters/fixed voice version).
- [ ] **By 4 Jan 2027:** upload FINAL v3 to YouTube unlisted (approved),
  verify link opens/plays/<5:00/captions, paste link into
  `docs/SUBMISSION.md`; mobile device screenshot pass.
- [ ] **By 11 Jan 2027:** HackerEarth form fields/declarations verified
  (login-walled; needs monu sign-in via secure flow if required);
  improvement checkpoint: judge re-score, fix only high-value safe items,
  freeze engine scores.
- [ ] **15 Jan 2027:** final freeze — full tests + `judge_check.py` +
  canonical flow + video link + GitHub public/current; submission text
  final with true live-Meko status and approved disclosure.
- [ ] **16 Jan 2027 10:00 AM IST:** pre-authorized auto-submit (never
  double-submit; personal declaration = stop and surface exact text).
- [ ] **17 Jan 2027 10:00 AM IST:** fallback check only if no receipt.
- Hard deadline **18 Jan 2027 1:29 PM IST** (17 Jan 11:59 PM PT).

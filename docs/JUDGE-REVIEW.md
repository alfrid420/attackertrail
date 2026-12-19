# AttackerTrail — Judge Review (self-test, 20 Dec 2026)

Tested as a judge would: fresh copy in a clean directory, README followed
literally, zero installs.

## What was checked

- `python3 -m unittest discover -s tests` → **38/38 pass**.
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
| Technical | 20 | 17 | Zero-dependency, layered, 38 tests, provenance/trace/export. Deterministic scoring, no real bank integration. |
| Innovation | 15 | 12 | Fingerprint recall across victims, suspected/confirmed/disputed lifecycle, contradiction detection, token counterfactual. Fingerprinting itself is known. |
| Presentation | 10 | 9 | Animated detective movie + video, simple English, honest metrics, detailed README. |
| **Total** | **100** | **78** | Competitive. With live Meko test + public GitHub + verified video link, ~85. |

## Remaining to reach ~85

1. Live Meko run with monu's free key (secure entry), refresh metrics.
2. Public GitHub repo verified open (push authorized; auth may be needed).
3. Video link verified opening from the submission form.
4. HackerEarth form fields checked live at scheduled submission
   (14 Jan 2027, fallback 16 Jan; deadline 17 Jan 11:59 PM PT).

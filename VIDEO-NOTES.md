# Demo video notes — AttackerTrail

**File:** `attackertrail-demo-video.mp4` — 3:52.50 (232.50 s), 1920x1080, 24 fps,
H.264 + AAC 48 kHz, 24,962,895 bytes (~23.8 MiB). Under the 5:00 limit.
**Visual patch (option A, 21 Dec 2026):** monu chose "keep voice A opening,
patch visuals only". The animation was re-rendered in the same genre-4 style
with safe-zone layout (see Verification below); the original audio track was
stream-copied unchanged, so the voice A opening is byte-for-byte the same
narration and timing/captions are unchanged.
**Script:** `attackertrail-demo-script.md` · **Captions:** burned in (bottom band),
plus `attackertrail-demo-captions.srt` (46 cues, boundaries snapped to narration pauses) alongside.
**Thumbnail/poster:** `thumbnail.png` (1920x1080, genre-4).

## What this is — and is not

A **fully animated story**, not static slides and not a screen recording:
multiple paper-poster characters move throughout — the attacker walks in and
reaches for the money (Day 0), five distinct agents (Signal Scout, Identity
Analyst, Transaction Analyst, Case Historian, Risk Arbiter) watch with tracking
eyes, clue chips fly into the shared-memory orb, the orange trail thread draws,
Day 23 he returns to a new victim, signs match 6/6, the block gate drops before
payout, the no-memory baseline misses him, and Day 24 a real customer walks
through allowed. Camera pan/zoom, walking legs, waving/pointing arms and
orbiting memory parts keep every scene in motion. After the ~38 s movie, the
same detective narration walks judges through the evidence (agents, Cases
A/B/baseline/C/D, trace/Meko honesty, end card).

Visuals are generated programmatically (PIL + ffmpeg) in the genre-4 style
(warm ivory, crimson/black type, ghost MEMORY, orange thread). They are an
animated illustration of the canonical run — **not** screenshots of the web UI
and not a claim of a live Meko run.

## Canonical scores shown (unchanged)

| Step | Risk | Recommendation | Fingerprint |
|---|---|---|---|
| A shared (Day 0) | 80.3 | Block | suspected trail, confidence 0.70 |
| B shared (Day 23) | 81.4 | Block | 6/6 match |
| B baseline (no memory) | 45.1 | Escalate | link missed 0/6 |
| C shared (Day 24) | 13.8 | Allow | cleared |
| D shared (Day 31) | 50.9 | Escalate | partial 3/6, human decides |

Day 0 honesty: he *reaches* for the money and is blocked (80.3) — no fake
successful payout is shown or narrated.

## Honesty points stated in the video

- All data synthetic; scoring deterministic.
- Demo mode mirrors the Meko datapack locally. Narration (recorded earlier)
  says live Meko testing is pending the owner's key; on-screen text in the
  patched visuals now states the current truth: **Meko Cloud
  live-verified** (shared-context scene and end card; Cloud all-check
  PASS 21 Dec 2026, `docs/meko-cloud-evidence.json`).
- Shared-memory parts named: memory, knowledge, conversations, artifacts,
  tracing, learning, sharing. Human analyst makes the final call; only a
  human Block verdict confirms a suspected trail.
- Token figures are estimates (chars / 4) and run-order dependent — said
  aloud and shown in the baseline scene.
- End card: `python3 app.py`, "Public GitHub repo link in submission" (no repo
  URL invented), live demo
  https://muse.ai/s/attackertrail-demo-lq6xgnxfh9pxtxz/7YMKuyrtNl8GwLBby0eqFXsDqqnD3IfUU_2AwLdW098

## Voice and captions

Opening 37.88 s is monu's chosen detective voice A
(`audio-samples/storytelling-a-detective.mp3`) used exactly. Continuation
synthesized in the closest deep US detective/storytelling catalog voice
(`avocado_v2:vdc_37945`, "Piqued Gravel", American/deep/intrigued; voice A's
catalog ID was not recorded, so identity is not claimed). Simple English,
suspicious true-story framing throughout. Captions burned in with libass in
the reserved bottom band; opening cues follow the recorded cue times
(0 / 7.4 / 15.1 / 21.4 / 26.3 / 30.3 / 32.7 s), later cues timed per scene;
identical text in the .srt. Audio loudnorm-normalized (mean about -17.5 dB,
max about -1.3 dB, no clipping).

**Voice honesty:** the opening (~38 s) is monu's chosen detective voice A,
used exactly as recorded. The continuation is a **different synthesized
voice** (closest catalog match found) — it is not voice A and identity
with voice A is not claimed. A listener may hear the change.

**Decision made — monu chose option A (21 Dec 2026, "Fix it then"):**
keep voice A opening exact, patch visuals only. Done in this version.
The voice change at ~0:38 remains and is not claimed to be one voice.

## Old version

Previous video (old UI, Indian English voice) kept as
`attackertrail-demo-video-old-ui.mp4` with `attackertrail-demo-captions-old-ui.srt`.
Do not submit the old one.

## Verification performed

- ffprobe on the final file (duration/resolution/codecs above).
- Frames extracted across all scenes (opening beats, agents, each case,
  baseline, benign/partial, memory, end card) and visually inspected:
  characters distinct and mid-motion, captions in the bottom band.
- **Frame audit (21 Dec 2026)** found real collisions in the previous
  render: opening agent labels occluded by the lower cast, Day 24 heading
  clipped by the shared-memory orb, end-card honesty line behind
  characters, end-card URL tiny, BLOCKED label behind the attacker's head.
- **Visual patch verification (21 Dec 2026, option A):** re-rendered with
  reserved caption band and safe zones; frames extracted and inspected at
  3/12/24/28/36/50/85/112/140/160/178/205/228 s — opening labels clear,
  Day 24 heading fully visible ("NOT A THIEF"), sign chips clear of the
  bank, score cards unobscured (80.3/81.4/45.1/13.8/50.9), shared-context
  labels clear of characters, end-card URL large in a panel, honesty line
  clear above the cast, BLOCKED label clear of the cage. Captions burned
  in the bottom band, readable, same 46-cue SRT (timing unchanged).
  Audio: stream-copied from the previous master; decoded samples identical
  (RMS diff 0.0, lag 0), mean -17.5 dB, max -1.1 dB, no clipping.
  Duration 232.500 s, 1920x1080, 24 fps, H.264 + AAC 48 kHz.
- **Meko Cloud honesty update (21 Dec 2026, later):** on-screen line in
  the shared-context scene (201.6-217.6 s) and end card (217.6 s-end)
  changed from "Local Meko live-verified / Cloud pending" to
  "Meko Cloud live-verified" after the Cloud all-check PASS. Only those
  two text lines were redrawn; audio stream-copied (stream MD5 identical
  to previous master, voice A opening exact), duration/captions/SRT
  timing unchanged. Frames re-inspected at 3 (opening), 160 (Day 24),
  202/205/215 (shared context), 218/228/231 (end card): new text clean,
  no collisions or remnants, captions readable. Thumbnail unaffected
  (opening unchanged). Master 24,962,895 bytes; upload copy
  15,924,691 bytes.
- Caption sync spot-checked against scene starts and opening cue times.

## Status

Not submitted or uploaded anywhere yet. Monu pre-authorized ContextCon
submission 2026-12-20 without asking again; scheduled submission
**16 Jan 2027 10:00 AM IST** (fallback check **17 Jan 2027 10:00 AM
IST**, never double-submit), deadline 17 Jan 2027 11:59 PM PT.
MP4 is gitignored (23.8 MiB) — upload/host this file for the form;
captions, script and thumbnail are in the repo.

## Upload copy (added 20 Dec 2026, overnight verification)
`attackertrail-demo-video-upload.mp4` — same patched 232.50 s visuals,
1920x1080 H.264/AAC, 15,924,691 bytes (~15.2 MiB, CRF 26, faststart).
Use this for form/host upload; keep the 23.8 MiB master as archival copy.

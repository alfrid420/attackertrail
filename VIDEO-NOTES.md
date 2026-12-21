# Demo video notes — AttackerTrail

**FINAL v3 hybrid version (21 Dec 2026, night)** —
`attackertrail-demo-video-FINAL-v3.mp4`, **191 s (3:11), 1920x1080,
24 fps, H.264 + AAC 48 kHz, faststart, 25,911,733 bytes,
sha256 977044ff3425fc01a318270917b7958145eb3da0e063ca61e0aef7f212d02af3**.
Well under the 5:00 limit. Not submitted or uploaded/hosted yet.
Use this newly named file only; earlier same-named attachments may be
cached by players. In v3 there is **no narration at all after 2:39**
through the proof and final card — clean instrumental pad only, final
GitHub line is visual text only, so it cannot repeat. Last-35-seconds
audio sample: `attackertrail-FINAL-v3-last35s-audio-sample.mp3`.

Structure: monu's fixed cute-agent animated story (2:39 of it, five
distinct fuzzy agents + hooded thief, normal bank on Earth, one softer
detective voice, labels/icons corrected) → **26 s real screen-recording
proof** (2:39–3:05) captured by clicking through the actual website
(`python3 app.py`): home with the same five agents/thief and the
"synthetic data" badge, Day 0 BLOCK risk 80.3 trail saved, Day 23
BLOCKED risk 81.4 with 6/6 signs matched, Day 24 ALLOW risk 13.8 —
real UI screens with simple-English captions and gentle zooms, clean
instrumental music bed with no narration (audio rebuilt 21 Dec night:
the first merge looped a source-tail fragment, repeating "on GitHub"
through the proof; narration now plays exactly once from monu's fixed
video, gently mastered, mean −16.1 dB, peak −1.5 dB) → original final card
(AttackerTrail, tagline, `github.com/alfrid420/attackertrail`,
`python3 app.py`). Proof captions: `attackertrail-proof-captions.srt`.
Thumbnail: `thumbnail.png` (final cute-agent frame).

Website characters were changed the same night to match the video cast
(teal DEVICE / purple IDENTITY / orange MONEY / mint MEMORY / pink
DECISION + hooded black thief); engine and scores unchanged, tests
111/111.

## Previous version (superseded, do not submit)

**Current version: v2 (21 Dec 2026, evening)** —
`attackertrail-demo-video-v2.mp4` (also copied to
`attackertrail-demo-video.mp4`), **165.04 s (2:45), 1920x1080, 24 fps,
H.264 + AAC 48 kHz, 55,291,173 bytes master / 18,016,526 bytes upload
copy** (`attackertrail-demo-video-v2-upload.mp4`, CRF 26, faststart).
Well under the 5:00 limit. Not submitted or uploaded/hosted yet.

Rebuilt per monu's feedback on v1 ("decent, not too great", 2D cartoonic,
voice changed after the opening, end card unnecessary):
- **One voice start to finish.** Entire narration synthesized in a single
  deep American serious detective voice (`avocado_v2:qvd_00571`), chosen
  by acoustic comparison to voice A (pitch 94 vs 96 Hz, centroid 1479 vs
  1540 Hz, band distance 0.018 vs 0.136 for the v1 continuation voice).
  Voice A's catalog ID was never recorded, so identity is not claimed —
  consistency is guaranteed, no splice, opening included.
- **3D animation**, not flat 2D: programmatic low-poly 3D renderer
  (`video-v2-render.py`, perspective camera dolly/orbit, depth, shadows,
  city/bank set, five distinct agents, hooded hacker, victim, customer,
  analyst, glowing Meko memory orb, orange trail in 3D space, gate
  dropping before payout).
- **Simpler explanation:** 358 words, plain English, problem → Day 0 →
  five agents → Day 23 6/6 → baseline 0/6 → Day 24 allow → partial
  human → how Meko is used → synthetic evidence → close.
- **No end card, no Muse name.** Ends with AttackerTrail, tagline,
  `github.com/alfrid420/attackertrail`, `python3 app.py`.
- Captions burned in bottom band + `attackertrail-demo-captions.srt`
  (38 cues). Script: `attackertrail-demo-script.md`.
  Thumbnail: `thumbnail.png` (v2 opening).

## Requirements checklist (ContextCon)
- Recorded demo video < 5 min: **yes — FINAL v3 is 3:11** (checklist below written for the v2 animation inside it).
- Shows the problem (repeat account-takeover attacker missed when cases
  are siloed): yes, scene 1.
- Five agents + shared Meko memory: yes, scenes 2 and 6 (memory,
  knowledge, conversations, artifacts/case files, tracing, learning,
  sharing named; human final call).
- Day 0 / Day 23 / Day 24 story with scores 80.3 Block, 6/6 Block,
  13.8 Allow: yes. Baseline miss 45.1 / 0/6: yes. Partial 3/6 human
  decides (50.9 on card in v1; narrated in v2): yes.
- Meko Cloud live-verified stated on screen + narrated: yes.
- Honest synthetic data + 95% vs 0% synthetic cohort: yes, said aloud.
- How to run + public GitHub: yes, closing frame. Repo public:
  https://github.com/alfrid420/attackertrail
- Documentation deliverable: README + `docs/` (separate from video).
- Remaining: host/upload the MP4 and verify the link at submission
  (scheduled 16 Jan 2027, fallback 17 Jan; deadline 17 Jan 11:59 PM PT).
  End card is **not** an official requirement.

## Honesty points
- All data synthetic; Day 0 he *reaches* for the money and is blocked —
  no fake payout. Canonical demo scores 80.3 / 81.4 6/6 / 45.1 / 13.8 /
  50.9; Meko Cloud live run Day 23 was 78.2 Block recall 6/6
  (`docs/meko-cloud-evidence.json`), narrated as live-tested and blocked.
- The animated story is an illustration of the canonical run; the
  2:39–3:05 segment is a real screen recording of the actual website
  running the canonical cases (Day 0 80.3 / Day 23 81.4 6/6 /
  Day 24 13.8), captured 21 Dec 2026 after the website characters
  were matched to the video cast.

## Verification performed (v2)
- ffprobe: 165.041667 s, 1920x1080, 24 fps, H.264 + AAC 48 kHz.
- Audio mean -17.2 dB, max -1.3 dB, no clipping; single synthesis voice
  documented above.
- Frames extracted from the encoded upload copy at
  2/20/35/62/85/108/135/155/163 s and inspected: first seconds show
  hacker + agents + bank + memory orb, titles/cards/captions clear, no
  text collisions, closing frame has no end card and no Muse name.
- Ground style made consistent across the whole render (early frames
  re-rendered after a renderer optimization).

## Old versions (do not submit)
- v1 genre-4 paper-poster video (3:52, voice change at ~0:38, end card):
  `attackertrail-demo-video-v1.mp4` / `-v1-upload.mp4`, script/captions
  `-v1` files.
- Old-UI video: `attackertrail-demo-video-old-ui.mp4`.
MP4s are gitignored; script, captions, thumbnail and renderer are in repo.

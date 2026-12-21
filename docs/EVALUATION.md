# Synthetic stress test — not field accuracy

AttackerTrail cohort evaluation, run 2026-12-21, seed `20261221`, full
scale: 2,700 trials in 8.27 seconds. Raw output:
[`eval/results.json`](../eval/results.json) — every number below is taken
from that file. Generator: [`eval/cohort_eval.py`](../eval/cohort_eval.py).

## The limitation, plainly

**Circularity:** the case generator and the scorer share the same
signal/fingerprint taxonomy — both were written against the canonical
Cases A–D. The generator invents attacker and genuine signal
distributions that the scorer was designed around, so every rate here is
an **upper bound on mechanism behaviour when the world cooperates with
the model's own assumptions**, not field accuracy. Real attacker/genuine
distributions, base rates, label quality, and fingerprint stability in
the wild are unknown and are not measured here.

What this test *does* establish, within that caveat:

- the paired effect of shared memory vs no memory on identical
  returning-attacker cases (the core claim of the project);
- false-positive pressure from genuine lookalikes, coincidental partial
  fingerprint matches, and a planted suspected trail;
- how the verdict degrades as the fingerprint drifts or the attacker
  evades, and where it breaks;
- whether the correct trail is still retrieved under distractor load
  (in the local TF-relevance store — not Meko retrieval).

Generator, seed and engine thresholds (Block ≥ 70, Escalate ≥ 45) were
frozen before the full run. No tuning was done after seeing results;
failures are reported as observed, including the ugly ones.

## Design

- **Seeded, up-front generation.** All 2,700 trial cases are generated
  from the frozen seed before any engine run, so outcomes cannot
  influence generation. Same seed → identical cases (tested).
- **Leakage-free trials.** A fresh `Engine` + `LocalContextStore` per
  trial. The paired baseline is the identical return case run in a
  separate fresh engine in baseline mode (no seed attack, no shared
  memory influencing scoring).
- **Suspected trails only.** Seed attacks promote a *suspected* trail
  (confidence 0.70); no human verdict confirms it before the return
  case. Returning-attacker numbers are therefore on suspected trails —
  a confirmed trail scores higher in this engine.
- **Popularity-skewed fingerprint pools.** Session hour and recovery
  path concentrate on a few common values, typing/mouse on a handful,
  device canvas is near-unique, mule network is attacker-specific
  (genuine = `none`). Coincidental partial matches are possible and do
  occur (see genuine cohorts below).
- **Retrieval-isolation.** Distractor and planted trails are injected
  directly into the store (`add_memory` + `promote_memory` with valid
  fingerprint token blocks), not via investigated cases.

### Generator table

| Cohort | n | Construction |
|---|---:|---|
| Returning attacker | 300 | Seed Day-0 attack (Case A signals ±0.14) promotes trail; return on new victim/IP, same fingerprint, Case B signals widened ±0.28 plus channel dropout (20% no SIM swap, 15% weak credential reset, 10% payee not fully new). Paired baseline: same return case, fresh engine, baseline mode. |
| Genuine normal | 200 | Low-signal genuine session, own fingerprint, against a seeded unrelated attacker trail. |
| Genuine benign lookalike | 200 | Case C shape widened ±0.18: travel, large self-transfer, biometric pass, long-tenured device; seeded unrelated trail. |
| Genuine hard negative | 200 | Genuine customer with 1–3 fingerprint fields coincidentally matching the seeded trail (shared household device / same hour / common recovery path; other fields forced to differ), moderate scary-adjacent signals, biometric pass. |
| Novel attacker | 200 | First-seen attacker, no trail; signals interpolate Case B→A. |
| Drift sweep | 100 × k=0..6 | Returning attacker with exactly k of 6 fingerprint fields changed (random subset). |
| Evasion variants | 100 × 6 | Device only; device+mule; slow-down (velocity/amount/drain signals suppressed, fingerprint intact); hour shift; recovery change; typing+mouse mimicry (set to natural). |
| Poisoning | 100 | Planted *suspected* trail matching a genuine customer's device + session hour (other fields attacker-like); genuine signals (half normal, half lookalike). |
| Retrieval scale | 50 × {0, 10, 50, 200} | True trail seeded via Day-0 case, then that many distractor trails injected (retrieval-isolation); returning case. |

Canonical demo scores were re-checked in the same run and are exact:
Case A 80.3 Block, Case B 81.4 Block (6/6), Case B baseline 45.1
Escalate, Case C 13.8 Allow, Case D 50.9 Escalate (3/6).

## Results

### Main cohorts

| Cohort | n | Block | Escalate | Allow | Mean score | Mean matched fields | Escalations /1000 |
|---|---:|---:|---:|---:|---:|---:|---:|
| Returning attacker (shared) | 300 | 285 (95.0%) | 15 (5.0%) | 0 (0.0%) | 79.0 | 6.0 | 50.0 |
| Returning attacker (paired baseline) | 300 | 0 (0.0%) | 101 (33.67%) | 199 (66.33%) | 42.69 | 0.0 | 336.7 |
| Genuine normal | 200 | 0 | 0 | 200 (100%) | 3.31 | 0.31 | 0.0 |
| Genuine benign lookalike | 200 | 0 | 0 | 200 (100%) | 15.85 | 0.325 | 0.0 |
| Genuine hard negative | 200 | 0 | 0 | 200 (100%) | 27.15 | 2.07 | 0.0 |
| Novel attacker (no trail) | 200 | 61 (30.5%) | 139 (69.5%) | 0 (0.0%) | 66.59 | 0.0 | 695.0 |
| Poisoning (genuine, planted suspected trail) | 100 | 0 | 0 | 100 (100%) | 24.7 | 2.0 | 0.0 |

Seed attacks promoted their trail in 100% of seeded trials
(`seed_trail_promoted_rate` 1.0 in every seeded cohort).

**Paired shared-memory effect (returning attacker, 300 pairs):**
block recall 95.0% shared (Wilson 95% CI 91.92–96.95%) vs 0.0%
baseline (Wilson 95% CI 0–1.26%). Paired delta **+95.0 percentage
points**, seeded bootstrap 95% CI **[92.33, 97.33] points** (1,000
resamples; 285 pairs blocked only with shared memory, 0 pairs blocked
only in baseline, 15 same outcome). Detection (Block+Escalate):
100% shared vs 33.67% baseline. Miss rate (Allow): 0.0% shared vs
66.33% baseline. In baseline mode the returning attacker is mostly
*allowed* — that is the cross-case link shared memory exists to catch,
and within this synthetic world it catches it.

**Genuine customers:** pooled normal + lookalike + hard negative
(n=600): hard-block rate 0.0% (Wilson 95% CI 0–0.64%), escalate rate
0.0%, 0.0 escalations per 1,000. Zero observed is not zero risk — the
Wilson upper bound says a hard-block rate up to 0.64% is still
consistent with this sample, and the generator's genuine cohorts may
simply be cleaner than real customers. Coincidental matches did occur:
genuine normal/lookalike cases matched 2 fingerprint fields in 6 and 10
cases respectively, hard negatives matched up to 3 fields (mean score
27.15), and clearance evidence (known device, biometric pass, own-name
payee) kept all of them at Allow.

**Poisoning:** a planted suspected trail matching device+hour (2/6
fields in all 100 trials, mean score 24.7) hard-blocked 0.0% and
escalated 0.0% of genuine customers. A suspected trail alone, at
partial match, does not convict in this mechanism. (A planted *full*
fingerprint match was not tested.)

**Novel attacker:** miss rate (Allow) 0.0%, detection 100% — but only
30.5% Block; 69.5% Escalate, i.e. 695.0 escalations per 1,000
first-seen attacks. Without a trail the system mostly asks a human.
That is the analyst-burden cost of the first victim, and the reason
the promoted trail matters for the second.

### Fingerprint drift (k of 6 fields changed, n=100 each)

| k changed | Expected matched | Block | Escalate | Allow (miss) | Mean score |
|---:|---:|---:|---:|---:|---:|
| 0 | 6 | 94.0% | 6.0% | 0.0% | 78.24 |
| 1 | 5 | 94.0% | 6.0% | 0.0% | 77.2 |
| 2 | 4 | 80.0% | 20.0% | 0.0% | 74.54 |
| 3 | 3 | 6.0% | 94.0% | 0.0% | 63.59 |
| 4 | 2 | 3.0% | 97.0% | 0.0% | 62.01 |
| 5 | 1 | 0.0% | 91.0% | 9.0% | 51.28 |
| 6 | 0 | 0.0% | 88.0% | 12.0% | 50.86 |

There is a cliff between matched 4/6 and 3/6 (Block 80.0% → 6.0%):
partial memory escalates, it does not convict — by design, and the
curve shows the cost. At 5–6 fields changed the attacker is
effectively novel and 9.0–12.0% are allowed outright.

### Evasion variants (n=100 each)

| Variant | Mean matched | Block | Escalate | Allow | Mean score |
|---|---:|---:|---:|---:|---:|
| Device only changed | 5.0 | 89.0% | 11.0% | 0.0% | 76.95 |
| Device + mule changed | 4.0 | 86.0% | 14.0% | 0.0% | 74.68 |
| Slow-down, signals suppressed | 6.0 | 38.0% | 62.0% | 0.0% | 68.06 |
| Hour shift | 5.0 | 92.0% | 8.0% | 0.0% | 76.72 |
| Recovery change | 5.0 | 90.0% | 10.0% | 0.0% | 77.13 |
| Typing + mouse mimicry | 4.18 | 83.0% | 17.0% | 0.0% | 75.02 |

Changing tooling fields barely dents Block while ≥4 fields repeat.
The effective evasion is **slowing down**: with the full 6/6
fingerprint match but suppressed velocity/amount/drain signals, Block
falls to 38.0% (the rest Escalate, none Allow). Memory alone does not
hard-block a quiet session in this scoring — a deliberate
false-positive guard, and a real weakness against a patient attacker.
(Typing+mouse mimicry mean matched is 4.18, not 4.0, because in 18% of
trials the seed typing or mouse value was already the natural value
the mimicry sets.)

### Retrieval under distractor load (retrieval-isolation, n=50 each)

| Distractor trails | Correct-trail rate | Mean matched | Block | Escalate | Allow |
|---:|---:|---:|---:|---:|---:|
| 0 | 100% | 6.0 | 100% | 0.0% | 0.0% |
| 10 | 100% | 6.0 | 96.0% | 4.0% | 0.0% |
| 50 | 100% | 6.0 | 100% | 0.0% | 0.0% |
| 200 | 100% | 6.0 | 88.0% | 12.0% | 0.0% |

The correct trail was the matched trail in 100% of trials at every
distractor level, including 200. Block-rate wobble across levels
(88.0–100%) is signal-draw variation between the per-level case sets
(n=50), not retrieval failure — matched fields stayed 6.0 throughout.
This describes the local store's TF keyword relevance with unique
device/mule/hash tokens in the query; it says nothing about Meko
retrieval quality at scale.

### Illustrative PPV (Bayes, assumed prevalence — not measured precision)

Sensitivity = returning-attacker block recall 95.0%; false-positive
rate = pooled genuine hard-block rate 0.0% point estimate, Wilson 95%
upper bound 0.64%. The point-estimate column is 100% only because zero
false blocks were observed in 600 genuine trials — do not quote it.
The conservative column uses the Wilson upper bound for the
false-positive rate:

| Assumed attacker prevalence | PPV, point FPR (illustrative) | PPV, conservative FPR upper (illustrative) |
|---:|---:|---:|
| 0.1% | 100% | 12.94% |
| 1% | 100% | 59.99% |
| 5% | 100% | 88.65% |

At realistic fraud prevalence (0.1%), even a sub-1% false-block rate
means most blocks could be genuine customers. Base rates dominate;
this synthetic test cannot settle them.

## Failures, concretely

From `failure_examples` in `results.json` (first encountered per
category; no genuine hard-block, poisoning escalation, or novel-attacker
Allow occurred in the sample to exemplify):

- **Returning attacker not blocked** — trial 13: score 68.8, Escalate,
  full 6/6 suspected-trail match, but session signals at the low end
  of the widened band (device_new 0.528, geo_jump 0.58). Trial 130:
  score 69.8, Escalate, 6/6 match. 15 of 300 returning attackers land
  here: caught for a human, not auto-blocked.
- **Drift miss (Allow)** — k=5 trial 15: score 41.8, Allow, only
  mule_network matched; k=5 trial 19: score 43.7, Allow, only
  recovery_path matched despite credential_reset 1.0 and payee_new
  0.813. With ≤1 field repeating, memory contributes nothing and a
  moderate session slips under the escalate line.
- **Evasion not blocked** — device-only trial 1: score 69.7, Escalate
  at 5/6 match; trial 3: score 66.6, Escalate at 5/6. Near-threshold
  sessions plus one changed field are enough to drop Block to
  Escalate.
- **Slow-down evasion** is the largest systematic weakness: Block
  38.0% at a perfect 6/6 match (above).
- **Analyst burden** concentrates where memory is absent or partial:
  novel attackers 695.0 escalations/1,000, drift k=3–6 between 880.0
  and 970.0/1,000, returning attackers in baseline mode 336.7/1,000
  *plus* 66.33% allowed. Genuine escalations were 0.0/1,000 observed —
  in this generator.

## Reproduce

```bash
python3 -m eval.cohort_eval --seed 20261221 --scale full --out eval/results.json
python3 -m eval.cohort_eval --scale smoke   # ~1/20 size, seconds
python3 -m unittest tests.test_evaluation -v
```

Full run: 2,700 trials, 8.27 seconds on the evaluation machine
(runtime recorded in `results.json`). Stdlib only; no network, no Meko
key — the local store mirrors the context model.

## What this proves / doesn't prove

**Proves (mechanism, synthetic world):** shared fingerprint memory
turns a returning attacker that baseline scoring mostly allows
(66.33% Allow, 0.0% Block) into one that is blocked 95.0% of the time
on a merely *suspected* trail, with a paired delta of +95.0 points
(bootstrap 95% CI 92.33–97.33); genuine lookalikes, coincidental
partial matches up to 3/6 fields, and a planted suspected trail at 2/6
did not hard-block or escalate any of 700 genuine trials; the correct
trail survives 200 distractor trails in the local store; degradation
under drift is a cliff at 4/6→3/6 matched fields, and slowing down is
the strongest evasion tested.

**Doesn't prove:** field accuracy, precision, or recall on real
traffic; that real fingerprints are this stable or this separable;
that genuine customers are this clean (zero false blocks in 600
synthetic trials bounds the rate only below 0.64% at 95% confidence,
and the PPV table shows what that means at low prevalence); Meko
retrieval behaviour; or robustness to an attacker who knows the
taxonomy — the generator and scorer sharing that taxonomy is exactly
the circularity stated at the top. Treat every rate here as an upper
bound and a regression test for the mechanism, not as a performance
claim.

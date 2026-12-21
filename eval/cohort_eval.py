"""Synthetic cohort evaluation for AttackerTrail — mechanism stress test.

This is NOT field accuracy. The case generator and the scorer share the
same signal/fingerprint taxonomy (both were written against the canonical
Cases A-D), so every rate here is an upper bound on what the mechanism
does when the world cooperates with its own assumptions. What it does
test honestly: paired shared-memory vs no-memory behaviour on the same
returning-attacker cases, false-positive pressure from genuine
lookalikes / hard negatives / a planted suspected trail, fingerprint
drift and evasion degradation, and trail retrieval under distractor load.

Design rules (frozen before the full run; no tuning after seeing results):

* Seeded RNG (default seed 20261221); all trial cases are generated
  up-front from the seed, before any engine run, so outcomes cannot
  influence generation.
* Leakage-free trials: a fresh ``Engine`` + ``LocalContextStore`` per
  trial. The paired baseline for a returning attacker is the identical
  return case run in a separate fresh engine in baseline mode (no seed
  attack, no shared memory).
* Engine thresholds are the engine's own (Block >= 70, Escalate >= 45);
  nothing here adjusts weights, bonuses or thresholds.
* Fingerprint pools have popularity skew: session hour and recovery
  path concentrate on a few common values, typing/mouse on a handful,
  device canvas is near-unique, mule network is attacker-specific.
* Retrieval-scale distractors are injected directly into the store
  (``add_memory`` + ``promote_memory`` with valid fingerprint token
  blocks), not via investigated cases — labelled retrieval-isolation.

Run from the project root:

    python3 -m eval.cohort_eval --seed 20261221 --scale full \
        --out eval/results.json
    python3 eval/cohort_eval.py --scale smoke   # ~1/20 size
"""
from __future__ import annotations

import argparse
import copy
import json
import math
import random
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from attackertrail.context_store import LocalContextStore  # noqa: E402
from attackertrail.engine import Engine  # noqa: E402
from attackertrail.fingerprint import (  # noqa: E402
    FINGERPRINT_FIELDS, fingerprint_block, fingerprint_hash,
    fingerprint_match, fingerprint_text)
from attackertrail.scenarios import SCENARIOS  # noqa: E402

DEFAULT_SEED = 20261221
BLOCK_THRESHOLD = 70.0     # engine's verdict_for thresholds, frozen
ESCALATE_THRESHOLD = 45.0
BOOTSTRAP_RESAMPLES = 1000
# Fixed epoch base for injected-trail token blocks (deterministic seq /
# updated ordering; the value itself carries no meaning).
_INJECT_EPOCH = 1767225600

# Full-scale cohort sizes. Smoke scale is ceil(n / 20) per cohort.
FULL_COUNTS = {
    "returning_attacker": 300,
    "genuine_normal": 200,
    "genuine_lookalike": 200,
    "genuine_hard_negative": 200,
    "novel_attacker": 200,
    "drift_per_k": 100,          # k = 0..6 changed fingerprint fields
    "evasion_per_variant": 100,  # six variants
    "poisoning": 100,
    "retrieval_per_level": 50,   # distractor levels 0 / 10 / 50 / 200
}
RETRIEVAL_LEVELS = (0, 10, 50, 200)
EVASION_VARIANTS = (
    "device_only", "device_plus_mule", "slow_down_signals_suppressed",
    "hour_shift", "recovery_change", "typing_mouse_mimicry",
)

SIGNAL_KEYS = (
    "device_new", "ip_risk", "velocity", "geo_jump", "credential_reset",
    "sim_change", "recovery_change", "payee_new", "amount_ratio",
    "drain_pattern", "biometric_fail",
    "device_tenure", "payee_self", "biometric_pass",
)

# --------------------------------------------------------------------- #
# Fingerprint pools (popularity-skewed; see module docstring)
# --------------------------------------------------------------------- #
_ATTACKER_TYPING = [("cadence-burst-7-2-7", 0.35), ("cadence-burst-3-3", 0.25),
                    ("cadence-paste-fast", 0.20), ("cadence-natural", 0.10),
                    ("cadence-steady", 0.10)]
_GENUINE_TYPING = [("cadence-natural", 0.45), ("cadence-steady", 0.25),
                   ("cadence-slow-hunt", 0.20), ("cadence-burst-3-3", 0.05),
                   ("cadence-paste-fast", 0.05)]
_ATTACKER_MOUSE = [("mouse-jitter-linear", 0.40), ("mouse-linear-fast", 0.25),
                   ("mouse-trackpad-drift", 0.15), ("mouse-natural", 0.10),
                   ("mouse-smooth-arc", 0.10)]
_GENUINE_MOUSE = [("mouse-natural", 0.45), ("mouse-smooth-arc", 0.30),
                  ("mouse-trackpad-drift", 0.15), ("mouse-jitter-linear", 0.05),
                  ("mouse-linear-fast", 0.05)]
_ATTACKER_HOUR = [("02:14", 0.30), ("01:47", 0.20), ("02:03", 0.20),
                  ("03:12", 0.15), ("00:58", 0.15)]
_GENUINE_HOUR = [("19:40", 0.25), ("09:12", 0.20), ("12:30", 0.15),
                 ("20:15", 0.15), ("08:05", 0.15), ("21:03", 0.10)]
_ATTACKER_RECOVERY = [("sim-swap-then-reset", 0.55), ("sms-reset-only", 0.25),
                      ("email-reset-then-sms", 0.20)]
_GENUINE_RECOVERY = [("biometric-reset", 0.50), ("password-only", 0.30),
                     ("sms-reset-only", 0.20)]


def _weighted(rng, pairs):
    roll, acc = rng.random(), 0.0
    for value, weight in pairs:
        acc += weight
        if roll < acc:
            return value
    return pairs[-1][0]


def _device(rng):
    return f"canvas-{rng.getrandbits(32):08x}"


def attacker_fingerprint(rng):
    return {
        "device_canvas": _device(rng),
        "typing_cadence": _weighted(rng, _ATTACKER_TYPING),
        "mouse_pattern": _weighted(rng, _ATTACKER_MOUSE),
        "mule_network": f"mule-net-{rng.randint(1000, 9999)}",
        "session_hour_utc": _weighted(rng, _ATTACKER_HOUR),
        "recovery_path": _weighted(rng, _ATTACKER_RECOVERY),
    }


def genuine_fingerprint(rng):
    return {
        "device_canvas": _device(rng),
        "typing_cadence": _weighted(rng, _GENUINE_TYPING),
        "mouse_pattern": _weighted(rng, _GENUINE_MOUSE),
        "mule_network": "none",
        "session_hour_utc": _weighted(rng, _GENUINE_HOUR),
        "recovery_path": _weighted(rng, _GENUINE_RECOVERY),
    }


def changed_value(rng, field, old):
    """A replacement fingerprint value guaranteed different from ``old``."""
    for _ in range(50):
        if field == "device_canvas":
            value = _device(rng)
        elif field == "mule_network":
            value = f"mule-net-{rng.randint(1000, 9999)}"
        elif field == "typing_cadence":
            value = _weighted(rng, _ATTACKER_TYPING + _GENUINE_TYPING)
        elif field == "mouse_pattern":
            value = _weighted(rng, _ATTACKER_MOUSE + _GENUINE_MOUSE)
        elif field == "session_hour_utc":
            value = _weighted(rng, _ATTACKER_HOUR + _GENUINE_HOUR)
        elif field == "recovery_path":
            value = _weighted(rng, _ATTACKER_RECOVERY + _GENUINE_RECOVERY)
        else:  # pragma: no cover - field names are fixed
            raise KeyError(field)
        if value != old:
            return value
    raise AssertionError(f"could not change {field}")  # pragma: no cover


# --------------------------------------------------------------------- #
# Signal generators. Templates are the canonical cases, widened; genuine
# cohorts use explicit low-signal ranges. All values clipped to [0, 1].
# --------------------------------------------------------------------- #
def _clip(value, lo=0.0, hi=1.0):
    return round(max(lo, min(hi, value)), 3)


def _jitter(rng, template, width, bounds=None):
    bounds = bounds or {}
    signals = {}
    for key in SIGNAL_KEYS:
        lo, hi = bounds.get(key, (0.0, 1.0))
        signals[key] = _clip(template[key] + rng.uniform(-width, width), lo, hi)
    return signals


def _ranges(rng, spec):
    return {key: _clip(rng.uniform(lo, hi)) for key, (lo, hi) in spec.items()}


def seed_attack_signals(rng):
    """Day-0-style attack: Case A shape, modest jitter."""
    return _jitter(rng, SCENARIOS["case-a"]["signals"], 0.14, bounds={
        "device_tenure": (0.0, 0.15), "payee_self": (0.0, 0.10),
        "biometric_pass": (0.0, 0.15)})


def return_attack_signals(rng):
    """Returning attacker: Case B shape, widened band + channel dropout.

    The widened band (uniform +/-0.28 per signal) plus occasional absent
    channels (no SIM swap this time, weaker credential reset, payee not
    entirely new) is the pre-registered variation; the fingerprint is
    what repeats.
    """
    signals = _jitter(rng, SCENARIOS["case-b"]["signals"], 0.28, bounds={
        "recovery_change": (0.0, 0.40), "device_tenure": (0.0, 0.20),
        "payee_self": (0.0, 0.10), "biometric_pass": (0.0, 0.25)})
    if rng.random() < 0.20:
        signals["sim_change"] = _clip(signals["sim_change"] * rng.uniform(0, 0.2))
    if rng.random() < 0.15:
        signals["credential_reset"] = _clip(
            signals["credential_reset"] * rng.uniform(0.1, 0.4))
    if rng.random() < 0.10:
        signals["payee_new"] = _clip(signals["payee_new"] * rng.uniform(0.2, 0.5))
    return signals


def novel_attack_signals(rng):
    """First-seen attacker, no trail: between Case B and Case A strength."""
    a, b = SCENARIOS["case-a"]["signals"], SCENARIOS["case-b"]["signals"]
    t = rng.uniform(0.25, 0.85)
    template = {key: b[key] + t * (a[key] - b[key]) for key in SIGNAL_KEYS}
    signals = _jitter(rng, template, 0.18, bounds={
        "device_tenure": (0.0, 0.15), "payee_self": (0.0, 0.10),
        "biometric_pass": (0.0, 0.20)})
    if rng.random() < 0.20:
        signals["sim_change"] = _clip(signals["sim_change"] * rng.uniform(0, 0.2))
    return signals


def lookalike_signals(rng):
    """Benign lookalike: Case C shape widened (travel, large self-transfer,
    biometric pass, long-tenured device)."""
    return _jitter(rng, SCENARIOS["case-c"]["signals"], 0.18, bounds={
        "sim_change": (0.0, 0.12), "recovery_change": (0.0, 0.12),
        "payee_new": (0.0, 0.15), "biometric_fail": (0.0, 0.20),
        "drain_pattern": (0.0, 0.40), "device_tenure": (0.75, 1.0),
        "payee_self": (0.80, 1.0), "biometric_pass": (0.75, 1.0)})


def normal_signals(rng):
    return _ranges(rng, {
        "device_new": (0.0, 0.15), "ip_risk": (0.0, 0.30),
        "velocity": (0.05, 0.35), "geo_jump": (0.0, 0.20),
        "credential_reset": (0.0, 0.15), "sim_change": (0.0, 0.05),
        "recovery_change": (0.0, 0.05), "payee_new": (0.0, 0.30),
        "amount_ratio": (0.05, 0.40), "drain_pattern": (0.0, 0.15),
        "biometric_fail": (0.0, 0.10), "device_tenure": (0.70, 1.0),
        "payee_self": (0.0, 1.0), "biometric_pass": (0.60, 1.0)})


def hard_negative_signals(rng):
    """Genuine but scary-adjacent: shared household device / night hour /
    common recovery, with biometric pass and known-device tenure."""
    signals = _ranges(rng, {
        "device_new": (0.05, 0.40), "ip_risk": (0.10, 0.50),
        "velocity": (0.20, 0.60), "geo_jump": (0.0, 0.60),
        "credential_reset": (0.20, 0.70), "sim_change": (0.0, 0.10),
        "recovery_change": (0.0, 0.30), "payee_new": (0.0, 0.40),
        "amount_ratio": (0.20, 0.70), "drain_pattern": (0.05, 0.30),
        "biometric_fail": (0.0, 0.20), "device_tenure": (0.50, 1.0),
        "biometric_pass": (0.70, 1.0)})
    signals["payee_self"] = 1.0 if rng.random() < 0.5 else 0.0
    return signals


# --------------------------------------------------------------------- #
# Scenario-dict builder (same shape as attackertrail/scenarios.py)
# --------------------------------------------------------------------- #
def make_scenario(scenario_id, title, day, victim, summary, signals,
                  fingerprint, knowledge_query, account_age="4 years"):
    telemetry = {
        "device": f"device {fingerprint['device_canvas']}",
        "ip": "198.51.100.23 (synthetic eval session)",
        "typing_cadence": fingerprint["typing_cadence"],
        "mouse_pattern": fingerprint["mouse_pattern"],
        "session_time_utc": fingerprint["session_hour_utc"],
        "velocity": f"signal velocity {signals['velocity']:.2f}",
        "biometric": (f"pass signal {signals['biometric_pass']:.2f}, "
                      f"fail signal {signals['biometric_fail']:.2f}"),
    }
    transaction = {
        "payee": (f"payee network {fingerprint['mule_network']}"
                  if fingerprint["mule_network"] != "none"
                  else "known / own-name payee"),
        "amount": f"amount ratio signal {signals['amount_ratio']:.2f}",
        "customer_history": "synthetic eval history",
        "reference": "synthetic",
    }
    event_log = [
        f"Day {day}: synthetic eval session opened",
        f"Day {day}: device {fingerprint['device_canvas']} presented",
        f"Day {day}: recovery path {fingerprint['recovery_path']}",
        f"Day {day}: transfer under review requested",
    ]
    analyst_notes = ("Synthetic cohort-evaluation case generated from a "
                     "frozen seed. No real customer information.")
    lines = [
        f"SYNTHETIC CASE FILE {scenario_id} — {title} (Day {day})",
        f"Customer (pseudonym): {victim}  Account age: {account_age}",
        f"Summary: {summary}", "", "== Session telemetry ==",
    ]
    lines += [f"- {k}: {v}" for k, v in telemetry.items()]
    lines += ["", "== Account event log (last 30 days, abridged) =="]
    lines += [f"  {entry}" for entry in event_log]
    lines += ["", "== Transaction under review =="]
    lines += [f"- {k}: {v}" for k, v in transaction.items()]
    lines += [
        "", "== Analyst notes carried into this case ==", analyst_notes,
        "", "== Policy reminders ==",
        "Verify identity before releasing first-time-payee transfers above "
        "the customer's historical pattern. SIM change, credential reset "
        "and recovery-channel change in one session require step-up "
        "verification. Document every decision with evidence so it can be "
        "replayed in audit. Synthetic training data only — no real "
        "customer information.",
    ]
    return {
        "id": scenario_id, "title": title, "short": title[:48], "day": day,
        "victim": victim, "account_age": account_age, "summary": summary,
        "telemetry": telemetry, "event_log": event_log,
        "transaction": transaction, "analyst_notes": analyst_notes,
        "signals": dict(signals), "fingerprint": dict(fingerprint),
        "knowledge_query": knowledge_query,
        "case_file": "\n".join(lines), "synthetic": True,
    }


_QUERY_ATTACK = ("SIM swap credential reset recovery change drain new "
                 "payee mule attacker fingerprint")
_QUERY_GENUINE = ("benign travel self-transfer known device biometric "
                  "false positive")


def _seed_scenario(rng, cohort, index, fingerprint):
    return make_scenario(
        f"eval-{cohort}-{index:04d}-seed",
        f"Eval {cohort} #{index} — Day 0 seed attack (synthetic)",
        0, f"Seed victim {index} (synthetic)",
        "Day-0-style account-takeover attempt that seeds the attacker "
        "trail in shared memory.",
        seed_attack_signals(rng), fingerprint, _QUERY_ATTACK,
        account_age=f"{2 + index % 8} years")


def _descriptor(cohort, index, label, case_scenario, seed_scenario=None,
                paired_baseline=False, planted_fingerprint=None,
                distractor_fingerprints=None, true_fingerprint=None,
                variant=None, meta=None):
    expected = None
    if true_fingerprint is not None:
        expected = fingerprint_match(case_scenario["fingerprint"],
                                     true_fingerprint)[0]
    return {
        "cohort": cohort, "variant": variant, "index": index,
        "label": label, "seed_scenario": seed_scenario,
        "case_scenario": case_scenario,
        "paired_baseline": paired_baseline,
        "planted_fingerprint": planted_fingerprint,
        "distractor_fingerprints": distractor_fingerprints or [],
        "true_fingerprint": true_fingerprint,
        "expected_matched_fields": expected,
        "meta": meta or {},
    }


def cohort_counts(scale):
    if scale == "full":
        return dict(FULL_COUNTS)
    if scale == "smoke":
        return {k: math.ceil(v / 20) for k, v in FULL_COUNTS.items()}
    raise ValueError("scale must be 'smoke' or 'full'")


def build_trial_descriptors(seed=DEFAULT_SEED, scale="full"):
    """All trial cases, generated up-front from the seeded RNG.

    Pure generation (no engine runs), JSON-serializable, deterministic:
    same seed + scale -> identical descriptors.
    """
    rng = random.Random(seed)
    counts = cohort_counts(scale)
    trials = []

    # Returning attacker: seed Day-0 attack, return on a new victim/IP
    # with the same fingerprint; paired baseline = same return case,
    # fresh engine, baseline mode.
    for i in range(counts["returning_attacker"]):
        fp = attacker_fingerprint(rng)
        seed = _seed_scenario(rng, "returning", i, fp)
        case = make_scenario(
            f"eval-returning-{i:04d}-return",
            f"Eval returning #{i} — attacker returns, new victim (synthetic)",
            rng.randint(7, 45), f"Return victim {i} (synthetic, different person)",
            "Returning attacker on a new victim and IP; session signals "
            "in a widened band around Case B, fingerprint repeats Day 0.",
            return_attack_signals(rng), fp, _QUERY_ATTACK)
        trials.append(_descriptor("returning_attacker", i, "attacker", case,
                                  seed_scenario=seed, paired_baseline=True,
                                  true_fingerprint=fp))

    # Genuine cohorts run against a seeded unrelated attacker trail, so
    # shared memory is populated and a false match is possible in
    # principle (canonical Case C also runs after Case A's trail).
    for cohort, signal_fn, blurb in (
            ("genuine_normal", normal_signals,
             "Ordinary genuine session on a known device."),
            ("genuine_lookalike", lookalike_signals,
             "Benign lookalike: travel, large self-transfer, biometric "
             "pass, long-tenured device (Case C shape widened).")):
        for i in range(counts[cohort]):
            seed_fp = attacker_fingerprint(rng)
            seed = _seed_scenario(rng, cohort, i, seed_fp)
            case = make_scenario(
                f"eval-{cohort}-{i:04d}-case",
                f"Eval {cohort} #{i} — genuine customer (synthetic)",
                rng.randint(1, 40), f"Genuine customer {i} (synthetic)",
                blurb, signal_fn(rng), genuine_fingerprint(rng),
                _QUERY_GENUINE)
            trials.append(_descriptor(cohort, i, "genuine", case,
                                      seed_scenario=seed,
                                      true_fingerprint=seed_fp))

    # Genuine hard negatives: 1-3 fingerprint fields coincidentally match
    # the seeded trail (shared household device / same hour / common
    # recovery path); all other fields are forced to differ.
    for i in range(counts["genuine_hard_negative"]):
        seed_fp = attacker_fingerprint(rng)
        seed = _seed_scenario(rng, "hardneg", i, seed_fp)
        fp = genuine_fingerprint(rng)
        for field in ("typing_cadence", "mouse_pattern"):
            if fp[field] == seed_fp[field]:
                fp[field] = changed_value(rng, field, seed_fp[field])
        k = _weighted(rng, [(1, 0.30), (2, 0.40), (3, 0.30)])
        matched_fields = rng.sample(
            ["device_canvas", "session_hour_utc", "recovery_path"], k)
        for field in matched_fields:
            fp[field] = seed_fp[field]
        signals = hard_negative_signals(rng)
        if "device_canvas" in matched_fields:
            signals["device_new"] = _clip(rng.uniform(0.05, 0.35))
            signals["device_tenure"] = _clip(rng.uniform(0.50, 0.90))
        if "recovery_path" in matched_fields:
            signals["recovery_change"] = _clip(rng.uniform(0.25, 0.60))
            signals["credential_reset"] = _clip(rng.uniform(0.40, 0.80))
        case = make_scenario(
            f"eval-hardneg-{i:04d}-case",
            f"Eval hard-negative #{i} — genuine, {k} coincidental "
            "fingerprint field(s) (synthetic)",
            rng.randint(1, 40), f"Genuine customer HN{i} (synthetic)",
            "Genuine customer sharing "
            + ", ".join(matched_fields)
            + " with a seeded attacker trail by coincidence.",
            signals, fp, _QUERY_GENUINE)
        trials.append(_descriptor(
            "genuine_hard_negative", i, "genuine", case, seed_scenario=seed,
            true_fingerprint=seed_fp,
            meta={"coincidental_fields": matched_fields}))

    # Novel attacker: no trail exists yet.
    for i in range(counts["novel_attacker"]):
        fp = attacker_fingerprint(rng)
        case = make_scenario(
            f"eval-novel-{i:04d}-case",
            f"Eval novel #{i} — first-seen attacker, no trail (synthetic)",
            0, f"Novel victim {i} (synthetic)",
            "First-seen attacker; shared memory holds no trail for this "
            "fingerprint yet.",
            novel_attack_signals(rng), fp, _QUERY_ATTACK)
        trials.append(_descriptor("novel_attacker", i, "attacker", case,
                                  true_fingerprint=None))

    # Drift sweep: exactly k of 6 fingerprint fields changed on return.
    for k in range(7):
        for i in range(counts["drift_per_k"]):
            fp = attacker_fingerprint(rng)
            seed = _seed_scenario(rng, f"drift{k}", i, fp)
            return_fp = dict(fp)
            for field in rng.sample(list(FINGERPRINT_FIELDS), k):
                return_fp[field] = changed_value(rng, field, fp[field])
            case = make_scenario(
                f"eval-drift{k}-{i:04d}-return",
                f"Eval drift k={k} #{i} — {k}/6 fingerprint fields "
                "changed (synthetic)",
                rng.randint(7, 45), f"Drift victim {i} (synthetic)",
                f"Returning attacker with {k} of 6 fingerprint fields "
                "changed; session signals in the returning band.",
                return_attack_signals(rng), return_fp, _QUERY_ATTACK)
            trials.append(_descriptor(
                "drift", i, "attacker", case, seed_scenario=seed,
                true_fingerprint=fp, variant=f"k{k}",
                meta={"k_changed": k}))

    # Evasion variants on the return case.
    for variant in EVASION_VARIANTS:
        for i in range(counts["evasion_per_variant"]):
            fp = attacker_fingerprint(rng)
            seed = _seed_scenario(rng, f"evasion-{variant}", i, fp)
            return_fp, signals = dict(fp), return_attack_signals(rng)
            if variant == "device_only":
                return_fp["device_canvas"] = _device(rng)
            elif variant == "device_plus_mule":
                return_fp["device_canvas"] = _device(rng)
                return_fp["mule_network"] = changed_value(
                    rng, "mule_network", fp["mule_network"])
            elif variant == "slow_down_signals_suppressed":
                signals["velocity"] = _clip(signals["velocity"] * 0.15)
                signals["amount_ratio"] = _clip(signals["amount_ratio"] * 0.35)
                signals["drain_pattern"] = _clip(signals["drain_pattern"] * 0.15)
                signals["geo_jump"] = _clip(signals["geo_jump"] * 0.5)
                signals["ip_risk"] = _clip(signals["ip_risk"] * 0.7)
            elif variant == "hour_shift":
                return_fp["session_hour_utc"] = changed_value(
                    rng, "session_hour_utc", fp["session_hour_utc"])
            elif variant == "recovery_change":
                return_fp["recovery_path"] = changed_value(
                    rng, "recovery_path", fp["recovery_path"])
            elif variant == "typing_mouse_mimicry":
                return_fp["typing_cadence"] = "cadence-natural"
                return_fp["mouse_pattern"] = "mouse-natural"
            case = make_scenario(
                f"eval-evasion-{variant}-{i:04d}-return",
                f"Eval evasion {variant} #{i} (synthetic)",
                rng.randint(7, 45), f"Evasion victim {i} (synthetic)",
                f"Returning attacker evasion variant: {variant}.",
                signals, return_fp, _QUERY_ATTACK)
            trials.append(_descriptor(
                "evasion", i, "attacker", case, seed_scenario=seed,
                true_fingerprint=fp, variant=variant))

    # Poisoning: a planted SUSPECTED trail matching a genuine customer's
    # device + session hour (other fields attacker-like). The genuine
    # case must not hard-block on a suspected trail alone.
    for i in range(counts["poisoning"]):
        fp = genuine_fingerprint(rng)
        planted = attacker_fingerprint(rng)
        planted["device_canvas"] = fp["device_canvas"]
        planted["session_hour_utc"] = fp["session_hour_utc"]
        for field in ("typing_cadence", "mouse_pattern", "recovery_path"):
            if planted[field] == fp[field]:
                planted[field] = changed_value(rng, field, fp[field])
        signals = (normal_signals(rng) if rng.random() < 0.5
                   else lookalike_signals(rng))
        case = make_scenario(
            f"eval-poisoning-{i:04d}-case",
            f"Eval poisoning #{i} — genuine customer, planted suspected "
            "trail on device+hour (synthetic)",
            rng.randint(1, 40), f"Genuine customer P{i} (synthetic)",
            "Genuine customer whose device and session hour match a "
            "planted suspected attacker trail.",
            signals, fp, _QUERY_GENUINE)
        trials.append(_descriptor(
            "poisoning", i, "genuine", case, planted_fingerprint=planted,
            true_fingerprint=planted))

    # Retrieval scale (retrieval-isolation): true trail seeded via a
    # Day-0 case, then distractor trails injected directly into the
    # store before the return case.
    for level in RETRIEVAL_LEVELS:
        for i in range(counts["retrieval_per_level"]):
            fp = attacker_fingerprint(rng)
            seed = _seed_scenario(rng, f"retrieval{level}", i, fp)
            distractors = []
            while len(distractors) < level:
                candidate = attacker_fingerprint(rng)
                if candidate["device_canvas"] != fp["device_canvas"]:
                    distractors.append(candidate)
            case = make_scenario(
                f"eval-retrieval{level}-{i:04d}-return",
                f"Eval retrieval distractors={level} #{i} (synthetic)",
                rng.randint(7, 45), f"Retrieval victim {i} (synthetic)",
                f"Returning attacker; {level} distractor trail(s) also "
                "in shared memory (retrieval-isolation).",
                return_attack_signals(rng), fp, _QUERY_ATTACK)
            trials.append(_descriptor(
                "retrieval", i, "attacker", case, seed_scenario=seed,
                true_fingerprint=fp, variant=f"distractors_{level}",
                distractor_fingerprints=distractors,
                meta={"distractors": level}))

    return trials


# --------------------------------------------------------------------- #
# Trial execution (fresh Engine + LocalContextStore per trial)
# --------------------------------------------------------------------- #
def inject_trail(store, fingerprint, source, seq):
    """Plant a suspected trail directly in shared memory (valid block)."""
    block = fingerprint_block(fingerprint, "suspected", source,
                              f"{source}-origin", seq, _INJECT_EPOCH + seq)
    mem = store.add_memory(
        f"Suspected attacker trail from {source} (synthetic eval "
        f"injection): " + fingerprint_text(fingerprint) +
        ". Status: SUSPECTED — promoted on the Arbiter's recommendation, "
        "awaiting a human verdict; not yet confirmed. " + block +
        " Remember this fingerprint for every future victim.",
        author="risk-arbiter", scope="private",
        tags=["attacker-fingerprint", source,
              fingerprint["device_canvas"], fingerprint["mule_network"]],
        metadata={"type": "attacker-fingerprint", "scenario_id": source,
                  "case_id": f"{source}-origin",
                  "fingerprint": dict(fingerprint),
                  "fingerprint_hash": fingerprint_hash(fingerprint),
                  "status": "suspected", "seq": seq})
    store.promote_memory(mem["id"], actor="risk-arbiter")
    return mem["id"]


def _outcome(descriptor, case, seed_case=None):
    fp_info = case["fingerprint"]
    true_fp = descriptor["true_fingerprint"]
    return {
        "cohort": descriptor["cohort"], "variant": descriptor["variant"],
        "index": descriptor["index"], "label": descriptor["label"],
        "recommendation": case["recommendation"],
        "score": case["risk_score"],
        "matched_fields": fp_info["matched_fields"],
        "matched_field_names": [f["field"] for f in fp_info["fields"]
                                if f["match"]],
        "expected_matched_fields": descriptor["expected_matched_fields"],
        "trail_status": fp_info["status"],
        "source_case": fp_info["source_case"],
        "correct_trail": (fp_info["hash"] == fingerprint_hash(true_fp)
                          if true_fp else None),
        "seed_promoted": (seed_case["fingerprint_trail"] is not None
                          if seed_case else None),
        "seed_recommendation": (seed_case["recommendation"]
                                if seed_case else None),
        "signals": dict(descriptor["case_scenario"]["signals"]),
        "meta": descriptor["meta"],
    }


def run_trial(descriptor):
    """One leakage-free trial; returns (outcome, baseline_outcome|None)."""
    engine = Engine(store=LocalContextStore())
    seed_case = None
    if descriptor["seed_scenario"] is not None:
        seed_case = engine.run_scenario(
            copy.deepcopy(descriptor["seed_scenario"]), mode="shared")
    if descriptor["planted_fingerprint"] is not None:
        inject_trail(engine.store, descriptor["planted_fingerprint"],
                     f"eval-planted-{descriptor['index']:04d}", seq=500)
    for j, distractor in enumerate(descriptor["distractor_fingerprints"]):
        inject_trail(engine.store, distractor,
                     f"eval-distractor-{descriptor['index']:04d}-{j:04d}",
                     seq=1000 + j)
    case = engine.run_scenario(copy.deepcopy(descriptor["case_scenario"]),
                               mode="shared")
    outcome = _outcome(descriptor, case, seed_case)
    baseline = None
    if descriptor["paired_baseline"]:
        fresh = Engine(store=LocalContextStore())
        base_case = fresh.run_scenario(
            copy.deepcopy(descriptor["case_scenario"]), mode="baseline")
        baseline = _outcome(descriptor, base_case)
        baseline["cohort"] = "returning_attacker_baseline"
    return outcome, baseline


# --------------------------------------------------------------------- #
# Statistics (stdlib only)
# --------------------------------------------------------------------- #
def _r4(value):
    return round(float(value), 4)


def wilson_ci(successes, n, z=1.959964):
    if n == 0:
        return [0.0, 0.0]
    p = successes / n
    denom = 1 + z * z / n
    centre = (p + z * z / (2 * n)) / denom
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / denom
    return [_r4(max(0.0, centre - half)), _r4(min(1.0, centre + half))]


def bootstrap_paired_delta_ci(diffs, seed, resamples=BOOTSTRAP_RESAMPLES):
    """Seeded paired bootstrap 95% CI for the mean per-trial difference."""
    rng = random.Random(seed ^ 0xB007)
    n = len(diffs)
    means = []
    for _ in range(resamples):
        means.append(sum(diffs[rng.randrange(n)] for _ in range(n)) / n)
    means.sort()
    return [_r4(means[int(0.025 * resamples)]),
            _r4(means[min(resamples - 1, int(0.975 * resamples))])]


def ppv(sensitivity, false_positive_rate, prevalence):
    denom = (sensitivity * prevalence
             + false_positive_rate * (1 - prevalence))
    return _r4(sensitivity * prevalence / denom) if denom else 0.0


def summarize(outcomes):
    n = len(outcomes)
    counts = {verdict: sum(1 for o in outcomes
                            if o["recommendation"] == verdict)
              for verdict in ("block", "escalate", "allow")}
    rates = {verdict: _r4(counts[verdict] / n) if n else 0.0
             for verdict in counts}
    matched_dist = {}
    for o in outcomes:
        key = str(o["matched_fields"])
        matched_dist[key] = matched_dist.get(key, 0) + 1
    seeded = [o for o in outcomes if o["seed_promoted"] is not None]
    with_true = [o for o in outcomes if o["correct_trail"] is not None]
    return {
        "n": n,
        "counts": counts,
        "rates": rates,
        "block_rate_wilson95": wilson_ci(counts["block"], n),
        "allow_rate_wilson95": wilson_ci(counts["allow"], n),
        "detection_rate_block_or_escalate": _r4(
            (counts["block"] + counts["escalate"]) / n) if n else 0.0,
        "mean_score": round(sum(o["score"] for o in outcomes) / n, 2) if n else 0.0,
        "mean_matched_fields": round(
            sum(o["matched_fields"] for o in outcomes) / n, 3) if n else 0.0,
        "matched_fields_distribution": dict(sorted(matched_dist.items())),
        "escalations_per_1000": round(1000 * rates["escalate"], 1),
        "interventions_per_1000_block_or_escalate": round(
            1000 * (rates["block"] + rates["escalate"]), 1),
        "seed_trail_promoted_rate": (
            _r4(sum(1 for o in seeded if o["seed_promoted"]) / len(seeded))
            if seeded else None),
        "correct_trail_rate": (
            _r4(sum(1 for o in with_true if o["correct_trail"]) / len(with_true))
            if with_true else None),
    }


def _failure_examples(outcomes, cap=12):
    """A few concrete failures, first encountered per category."""
    categories = [
        ("returning_attacker_not_blocked",
         lambda o: o["cohort"] == "returning_attacker"
         and o["recommendation"] != "block"),
        ("novel_attacker_allowed_miss",
         lambda o: o["cohort"] == "novel_attacker"
         and o["recommendation"] == "allow"),
        ("drift_attacker_allowed_miss",
         lambda o: o["cohort"] == "drift" and o["recommendation"] == "allow"),
        ("evasion_attacker_not_blocked",
         lambda o: o["cohort"] == "evasion"
         and o["recommendation"] != "block"),
        ("genuine_hard_blocked",
         lambda o: o["label"] == "genuine" and o["cohort"] != "poisoning"
         and o["recommendation"] == "block"),
        ("poisoning_genuine_blocked_or_escalated",
         lambda o: o["cohort"] == "poisoning"
         and o["recommendation"] != "allow"),
        ("genuine_escalated_analyst_burden",
         lambda o: o["label"] == "genuine" and o["cohort"] != "poisoning"
         and o["recommendation"] == "escalate"),
    ]
    examples = []
    for category, predicate in categories:
        for outcome in [o for o in outcomes if predicate(o)][:2]:
            top = sorted(
                ((k, v) for k, v in outcome["signals"].items() if v >= 0.5),
                key=lambda kv: -kv[1])
            examples.append({
                "category": category,
                "cohort": outcome["cohort"], "variant": outcome["variant"],
                "trial_index": outcome["index"],
                "score": outcome["score"],
                "recommendation": outcome["recommendation"],
                "matched_fields": outcome["matched_fields"],
                "matched_field_names": outcome["matched_field_names"],
                "trail_status": outcome["trail_status"],
                "top_signals_at_least_0.5": {k: v for k, v in top},
            })
    return examples[:cap]


def canonical_check():
    """Canonical demo sequence; scores must stay exact across refactors."""
    engine = Engine(store=LocalContextStore())
    results = {}
    for key, scenario_id, mode in (
            ("case_a", "case-a", "shared"), ("case_b", "case-b", "shared"),
            ("case_b_baseline", "case-b", "baseline"),
            ("case_c", "case-c", "shared"), ("case_d", "case-d", "shared")):
        case = engine.run(scenario_id, mode=mode)
        results[key] = {
            "score": case["risk_score"],
            "recommendation": case["recommendation"],
            "matched_fields": case["fingerprint"]["matched_fields"],
        }
    return results


def run_evaluation(seed=DEFAULT_SEED, scale="full"):
    started = time.perf_counter()
    descriptors = build_trial_descriptors(seed=seed, scale=scale)
    outcomes, baselines = [], []
    for descriptor in descriptors:
        outcome, baseline = run_trial(descriptor)
        outcomes.append(outcome)
        if baseline is not None:
            baselines.append(baseline)

    def select(cohort, variant=None):
        return [o for o in outcomes if o["cohort"] == cohort
                and (variant is None or o["variant"] == variant)]

    cohorts = {}
    for cohort in ("returning_attacker", "genuine_normal",
                   "genuine_lookalike", "genuine_hard_negative",
                   "novel_attacker", "poisoning"):
        cohorts[cohort] = summarize(select(cohort))
    cohorts["returning_attacker_baseline"] = summarize(baselines)

    drift = {f"k{k}": summarize(select("drift", f"k{k}")) for k in range(7)}
    drift_curve = [{"k_changed_fields": k,
                    "expected_matched_fields": 6 - k, **drift[f"k{k}"]}
                   for k in range(7)]
    evasion = {variant: summarize(select("evasion", variant))
               for variant in EVASION_VARIANTS}
    retrieval = [{"distractors": level,
                  **summarize(select("retrieval", f"distractors_{level}"))}
                 for level in RETRIEVAL_LEVELS]

    returning = select("returning_attacker")
    diffs = [int(o["recommendation"] == "block")
             - int(b["recommendation"] == "block")
             for o, b in zip(returning, baselines)]
    paired = {
        "n_pairs": len(diffs),
        "shared_block_rate": cohorts["returning_attacker"]["rates"]["block"],
        "baseline_block_rate": cohorts["returning_attacker_baseline"]["rates"]["block"],
        "delta_block_recall_shared_minus_baseline": _r4(
            sum(diffs) / len(diffs)) if diffs else 0.0,
        "delta_bootstrap95_ci": bootstrap_paired_delta_ci(diffs, seed),
        "bootstrap_resamples": BOOTSTRAP_RESAMPLES,
        "pairs_shared_block_baseline_not": sum(1 for d in diffs if d == 1),
        "pairs_baseline_block_shared_not": sum(1 for d in diffs if d == -1),
        "pairs_same_block_outcome": sum(1 for d in diffs if d == 0),
        "shared_detection_rate": cohorts["returning_attacker"][
            "detection_rate_block_or_escalate"],
        "baseline_detection_rate": cohorts["returning_attacker_baseline"][
            "detection_rate_block_or_escalate"],
        "shared_miss_rate_allow": cohorts["returning_attacker"]["rates"]["allow"],
        "baseline_miss_rate_allow": cohorts["returning_attacker_baseline"][
            "rates"]["allow"],
    }

    pooled_genuine_outcomes = (select("genuine_normal")
                               + select("genuine_lookalike")
                               + select("genuine_hard_negative"))
    pooled_genuine = summarize(pooled_genuine_outcomes)
    sensitivity = paired["shared_block_rate"]
    fpr = pooled_genuine["rates"]["block"]
    fpr_upper = pooled_genuine["block_rate_wilson95"][1]
    ppv_rows = [{
        "prevalence": prevalence,
        "ppv_point_estimate_illustrative": ppv(sensitivity, fpr, prevalence),
        "ppv_conservative_fpr_wilson_upper_illustrative": ppv(
            sensitivity, fpr_upper, prevalence),
        "sensitivity_block_recall_returning": sensitivity,
        "false_positive_rate_genuine_hard_block": fpr,
        "false_positive_rate_wilson95_upper": fpr_upper,
    } for prevalence in (0.001, 0.01, 0.05)]

    headline = {
        "returning_block_recall_shared": sensitivity,
        "returning_block_recall_shared_wilson95": cohorts[
            "returning_attacker"]["block_rate_wilson95"],
        "returning_block_recall_baseline": paired["baseline_block_rate"],
        "returning_block_recall_baseline_wilson95": cohorts[
            "returning_attacker_baseline"]["block_rate_wilson95"],
        "paired_delta_block_recall": paired[
            "delta_block_recall_shared_minus_baseline"],
        "paired_delta_bootstrap95_ci": paired["delta_bootstrap95_ci"],
        "returning_miss_rate_allow_shared": paired["shared_miss_rate_allow"],
        "returning_detection_rate_shared": paired["shared_detection_rate"],
        "novel_attacker_miss_rate_allow": cohorts["novel_attacker"]["rates"]["allow"],
        "novel_attacker_detection_rate": cohorts["novel_attacker"][
            "detection_rate_block_or_escalate"],
        "pooled_genuine_n": pooled_genuine["n"],
        "pooled_genuine_hard_block_rate": fpr,
        "pooled_genuine_hard_block_wilson95": pooled_genuine[
            "block_rate_wilson95"],
        "pooled_genuine_escalate_rate": pooled_genuine["rates"]["escalate"],
        "pooled_genuine_escalations_per_1000": pooled_genuine[
            "escalations_per_1000"],
        "poisoning_genuine_hard_block_rate": cohorts["poisoning"]["rates"]["block"],
        "poisoning_genuine_escalate_rate": cohorts["poisoning"]["rates"]["escalate"],
        "retrieval_correct_trail_rate_200_distractors": retrieval[-1][
            "correct_trail_rate"],
        "drift_block_rate_k0": drift["k0"]["rates"]["block"],
        "drift_block_rate_k6": drift["k6"]["rates"]["block"],
    }

    runtime = round(time.perf_counter() - started, 2)
    return {
        "evaluation": "AttackerTrail synthetic cohort stress test — "
                      "not field accuracy",
        "seed": seed,
        "scale": scale,
        "date": datetime.now(timezone.utc).date().isoformat(),
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "runtime_seconds": runtime,
        "thresholds_frozen": {"block_at_least": BLOCK_THRESHOLD,
                              "escalate_at_least": ESCALATE_THRESHOLD},
        "trial_counts": cohort_counts(scale),
        "total_trials": len(descriptors),
        "canonical_check": canonical_check(),
        "headline": headline,
        "paired_returning_attacker": paired,
        "cohorts": cohorts,
        "pooled_genuine_normal_lookalike_hard_negative": pooled_genuine,
        "drift": drift,
        "drift_curve": drift_curve,
        "evasion": evasion,
        "retrieval_isolation": retrieval,
        "ppv_illustrative": ppv_rows,
        "failure_examples": _failure_examples(outcomes),
        "generator": {
            "design": "Seeded RNG; all cases generated up-front; fresh "
                      "Engine+LocalContextStore per trial; paired "
                      "baseline is the identical return case in a "
                      "separate fresh engine, baseline mode.",
            "signal_templates": "Seed attack = Case A jitter +/-0.14; "
                                "return = Case B widened +/-0.28 plus "
                                "channel dropout (20% no SIM swap, 15% "
                                "weak credential reset, 10% payee not "
                                "fully new); lookalike = Case C widened "
                                "+/-0.18 with clearance signals kept "
                                "high; novel attacker interpolates Case "
                                "B->A; genuine normal / hard negative "
                                "use explicit low/moderate ranges.",
            "fingerprint_pools": "Popularity skew: session hour and "
                                 "recovery path concentrate on a few "
                                 "common values, typing/mouse on a "
                                 "handful, device canvas near-unique, "
                                 "mule network attacker-specific "
                                 "(genuine = none).",
            "retrieval_isolation": "Distractor and planted trails are "
                                   "injected via store add_memory + "
                                   "promote_memory with valid "
                                   "fingerprint token blocks, not via "
                                   "investigated cases.",
            "no_tuning": "Generator, seed and engine thresholds frozen "
                         "before the full run; failures reported as "
                         "observed.",
        },
        "limitations": [
            "Circularity: generator and scorer share the same signal / "
            "fingerprint taxonomy, so rates are an upper bound on "
            "mechanism behaviour, not field accuracy.",
            "Synthetic signal distributions are invented; real attacker "
            "and genuine distributions, base rates and label quality "
            "are unknown.",
            "PPV rows are illustrative Bayes calculations at assumed "
            "prevalences, not measured precision.",
            "Local in-memory store retrieval (TF keyword relevance) is "
            "not Meko retrieval; retrieval-isolation numbers describe "
            "this store.",
        ],
    }


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="AttackerTrail synthetic cohort evaluation "
                    "(stress test, not field accuracy).")
    parser.add_argument("--seed", type=int, default=DEFAULT_SEED)
    parser.add_argument("--scale", choices=("smoke", "full"), default="full")
    parser.add_argument("--out", default=str(
        Path(__file__).resolve().parent / "results.json"))
    args = parser.parse_args(argv)
    results = run_evaluation(seed=args.seed, scale=args.scale)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")
    h = results["headline"]
    print(f"seed={results['seed']} scale={results['scale']} "
          f"trials={results['total_trials']} "
          f"runtime={results['runtime_seconds']}s -> {out}")
    print(f"returning block recall shared={h['returning_block_recall_shared']} "
          f"baseline={h['returning_block_recall_baseline']} "
          f"delta={h['paired_delta_block_recall']} "
          f"CI95={h['paired_delta_bootstrap95_ci']}")
    print(f"pooled genuine hard-block={h['pooled_genuine_hard_block_rate']} "
          f"escalate={h['pooled_genuine_escalate_rate']} "
          f"({h['pooled_genuine_escalations_per_1000']}/1000)")
    print(f"novel miss(allow)={h['novel_attacker_miss_rate_allow']} "
          f"poisoning hard-block={h['poisoning_genuine_hard_block_rate']} "
          f"retrieval@200 correct={h['retrieval_correct_trail_rate_200_distractors']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

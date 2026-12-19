"""The five AttackerTrail agents.

Deterministic evidence scoring (no LLM key needed): each agent owns a slice
of the signals, applies learning weights from analyst feedback, cites the
shared memories / knowledge docs it used (provenance), and writes its finding
back to memory — private first, then the Arbiter promotes what the whole
team must remember. An optional LLM could rephrase findings, but scoring and
provenance stay deterministic and auditable either way.
"""
from __future__ import annotations

AGENTS = [
    {"id": "signal-scout", "name": "Signal Scout", "icon": "◉",
     "role": "Device, IP and velocity signals"},
    {"id": "identity-analyst", "name": "Identity Analyst", "icon": "⬡",
     "role": "Credential, SIM and recovery-channel changes"},
    {"id": "transaction-analyst", "name": "Transaction Analyst", "icon": "⬢",
     "role": "Payee, amount and drain pattern"},
    {"id": "case-historian", "name": "Case Historian", "icon": "◈",
     "role": "Searches shared memory for prior attacker fingerprints"},
    {"id": "risk-arbiter", "name": "Risk Arbiter", "icon": "⚖",
     "role": "Weighs evidence, flags contradictions, proposes verdict"},
]

# signal -> (weight, human label when it fires)
SIGNAL_DEFS = {
    "device_new": (22, "brand-new device for this customer"),
    "ip_risk": (14, "risky / anonymised IP"),
    "velocity": (14, "burst of sensitive actions"),
    "geo_jump": (12, "impossible-travel geography jump"),
    "credential_reset": (20, "credential reset in this session"),
    "sim_change": (24, "SIM swap immediately before the session"),
    "recovery_change": (20, "recovery channel changed in this session"),
    "payee_new": (20, "first-ever payee"),
    "amount_ratio": (18, "amount far above customer history"),
    "drain_pattern": (22, "balance-drain pattern (tranches / near-total)"),
    "biometric_fail": (14, "biometric check failed or bypassed"),
}
CLEARANCE_DEFS = {
    "device_tenure": (18, "long-tenured known device"),
    "payee_self": (20, "payee is the customer's own account"),
    "biometric_pass": (16, "biometric verification passed"),
}

AGENT_SIGNALS = {
    "signal-scout": ["device_new", "ip_risk", "velocity", "geo_jump"],
    "identity-analyst": ["credential_reset", "sim_change", "recovery_change",
                         "biometric_fail"],
    "transaction-analyst": ["payee_new", "amount_ratio", "drain_pattern"],
}


def score_signals(signals, keys, weights=None):
    """Weighted 0-100 score for one agent's signal slice."""
    weights = weights or {}
    total_weight = sum(SIGNAL_DEFS[k][0] for k in keys) or 1
    earned = 0.0
    evidence = []
    for key in keys:
        weight, label = SIGNAL_DEFS[key]
        value = float(signals.get(key, 0.0))
        learned = float(weights.get(key, 1.0))
        contribution = weight * value * learned
        earned += contribution
        if value >= 0.35:
            evidence.append({
                "signal": key, "label": label, "strength": round(value, 2),
                "points": round(contribution, 1),
                "learning_weight": learned,
                "severity": "high" if value >= 0.75 else "medium",
            })
    score = max(0.0, min(100.0, 100.0 * earned / total_weight))
    return round(score, 1), evidence


def clearance(signals):
    """Benign evidence that actively clears a case (Case C guard)."""
    points = 0.0
    evidence = []
    for key, (weight, label) in CLEARANCE_DEFS.items():
        value = float(signals.get(key, 0.0))
        if value >= 0.5:
            points += weight * value
            evidence.append({"signal": key, "label": label,
                             "strength": round(value, 2),
                             "points": round(-weight * value, 1),
                             "severity": "clearing"})
    return round(points, 1), evidence


def verdict_for(risk_score):
    if risk_score >= 70:
        return "block"
    if risk_score >= 45:
        return "escalate"
    return "allow"


def detect_contradictions(agent_results):
    """Flag where agents disagree — disagreement is information, not noise."""
    contradictions = []
    scored = [r for r in agent_results if r["agent_id"] not in ("risk-arbiter", "case-historian")]
    if len(scored) >= 2:
        hi = max(scored, key=lambda r: r["score"])
        lo = min(scored, key=lambda r: r["score"])
        if hi["score"] - lo["score"] >= 35:
            contradictions.append({
                "type": "agent-disagreement",
                "summary": (f"{hi['name']} scores {hi['score']:.0f}/100 but "
                            f"{lo['name']} scores {lo['score']:.0f}/100 — "
                            "evidence conflicts; Arbiter must resolve, not average blindly."),
                "agents": [hi["agent_id"], lo["agent_id"]],
                "severity": "high" if hi["score"] - lo["score"] >= 50 else "medium",
            })
    by_id = {r["agent_id"]: r for r in agent_results}
    scout = by_id.get("signal-scout")
    historian = by_id.get("case-historian")
    if scout and historian:
        if scout["score"] >= 35 and historian.get("fingerprint_match", 0) == 0 \
                and historian.get("clearance_points", 0) >= 20:
            contradictions.append({
                "type": "scary-signals-but-cleared",
                "summary": ("Surface signals look like an attack, but identity/"
                            "memory evidence clears the customer — classic "
                            "false-positive shape. Blocking here punishes a "
                            "travelling customer."),
                "agents": ["signal-scout", "case-historian"],
                "severity": "medium",
            })
        matched = historian.get("fingerprint_match", 0)
        status = historian.get("fingerprint_status")
        if matched >= 4 and status == "disputed":
            contradictions.append({
                "type": "disputed-trail-match",
                "summary": ("Shared memory matches a fingerprint a human "
                            "previously disputed (Allow verdict). The trail is "
                            "evidence to review, not a conviction — it must "
                            "not auto-block this customer."),
                "agents": ["signal-scout", "case-historian"],
                "severity": "medium",
            })
        elif matched >= 4 and scout["score"] < 75:
            contradictions.append({
                "type": "moderate-session-known-attacker",
                "summary": ("This session alone looks only moderately risky, yet "
                            f"shared memory matches a {status or 'known'} "
                            "attacker fingerprint. Siloed scoring would "
                            "under-react; memory changes the verdict."),
                "agents": ["signal-scout", "case-historian"],
                "severity": "high",
            })
        elif 2 <= matched <= 3:
            contradictions.append({
                "type": "partial-fingerprint-match",
                "summary": (f"Only {matched}/6 fingerprint fields repeat a "
                            "prior trail — same attacker with new tooling, or "
                            "a copycat? Partial memory escalates to a human; "
                            "it does not convict on its own."),
                "agents": ["signal-scout", "case-historian"],
                "severity": "medium",
            })
    return contradictions

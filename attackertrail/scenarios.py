"""Seeded SYNTHETIC scenarios for AttackerTrail.

Every person, account, device and amount here is invented for the demo and
labelled synthetic in the UI, exports and docs. No real customer data.

Story arc (the <2-minute demo):
  Case A, Day 0  — account-takeover (ATO) attempt. Agents investigate, learn
                   the attacker fingerprint and promote it to shared memory.
  Case B, Day 23 — a different victim, a different IP. The device/behaviour
                   fingerprint matches Case A memory; the Case Historian
                   recalls it and the takeover is stopped before payout.
                   In baseline (no shared memory) mode the link is missed.
  Case C, Day 24 — a benign lookalike: travel + a large transfer look scary
                   to one agent, but shared memory + identity evidence clear
                   it. The false-positive guard.
  Case D, Day 31 — a partial trail: 3/6 fingerprint fields repeat Case A,
                   the rest is new tooling. Memory escalates, not convicts.
"""
from __future__ import annotations

# Fingerprint encoding/parsing lives in fingerprint.py (text-embedded token
# blocks that survive the memory round-trip); re-exported here for callers.
from .fingerprint import fingerprint_match, fingerprint_text  # noqa: F401

# The attacker fingerprint that Case A learns and Case B repeats.
ATTACKER_FINGERPRINT = {
    "device_canvas": "canvas-9f3ac41e",
    "typing_cadence": "cadence-burst-7-2-7",
    "mouse_pattern": "mouse-jitter-linear",
    "mule_network": "mule-net-4417",
    "session_hour_utc": "02:14",
    "recovery_path": "sim-swap-then-reset",
}

PLAYBOOK_DOCS = [
    {
        "title": "ATO Playbook — SIM swap then credential reset",
        "tags": ["ato", "sim-swap", "credential-reset", "recovery"],
        "text": (
            "Account takeover pattern: attacker obtains a SIM swap, then uses "
            "the phone number to reset credentials and change recovery channels "
            "before adding a new payee. SIM change plus credential reset plus "
            "recovery-channel change inside one session is a high-confidence "
            "takeover sequence. Recommended action: block payout, freeze "
            "recovery changes, require in-person or hardware-key verification."
        ),
    },
    {
        "title": "ATO Playbook — Drain pattern to a new mule payee",
        "tags": ["drain", "mule", "new-payee", "velocity"],
        "text": (
            "Drain pattern: a first-ever payee receives a transfer close to the "
            "available balance, often split into two tranches minutes apart, "
            "shortly after account settings change. New payee plus amount far "
            "above the customer's history plus rapid second tranche indicates "
            "money-mule cash-out. Recommended action: hold the transfer and "
            "escalate to a human analyst before release."
        ),
    },
    {
        "title": "Benign lookalikes — travel and self-transfers",
        "tags": ["benign", "travel", "self-transfer", "false-positive"],
        "text": (
            "Benign lookalike pattern: a long-tenured device appears in a new "
            "city (travel), the customer passes biometric verification, and a "
            "large transfer goes to an account in the customer's own name or a "
            "long-known payee. New geography and large amount alone are weak "
            "signals when device tenure, biometrics and payee identity agree. "
            "Recommended action: allow, and record the clearance so future "
            "agents do not re-flag the same customer."
        ),
    },
    {
        "title": "Attacker fingerprinting — what to remember",
        "tags": ["fingerprint", "device", "behaviour", "memory"],
        "text": (
            "Attackers rotate IPs and victims but reuse tooling: device canvas "
            "hash, typing cadence, mouse movement pattern, session timing and "
            "mule payee network persist across attacks weeks apart. Remember "
            "the fingerprint, not just the IP. A fingerprint match against a "
            "prior confirmed attack should escalate even when the current "
            "session looks only moderately risky in isolation."
        ),
    },
]


def _case_file(s):
    """A realistic, verbose case file — this is what a siloed baseline
    pipeline would re-send to every agent step (token measurement input)."""
    lines = [
        f"SYNTHETIC CASE FILE {s['id']} — {s['title']} (Day {s['day']})",
        f"Customer (pseudonym): {s['victim']}  Account age: {s['account_age']}",
        f"Summary: {s['summary']}",
        "",
        "== Session telemetry ==",
    ]
    for key, value in s["telemetry"].items():
        lines.append(f"- {key}: {value}")
    lines += ["", "== Account event log (last 30 days, abridged) =="]
    lines += [f"  {entry}" for entry in s["event_log"]]
    lines += ["", "== Transaction under review =="]
    for key, value in s["transaction"].items():
        lines.append(f"- {key}: {value}")
    lines += [
        "",
        "== Analyst notes carried into this case ==",
        s["analyst_notes"],
        "",
        "== Policy reminders ==",
        "Verify identity before releasing first-time-payee transfers above the "
        "customer's historical pattern. SIM change, credential reset and "
        "recovery-channel change in one session require step-up verification. "
        "Document every decision with evidence so it can be replayed in audit. "
        "Synthetic training data only — no real customer information.",
    ]
    return "\n".join(lines)


_CASES = [
    {
        "id": "case-a",
        "title": "Case A — Day 0: the first takeover attempt",
        "short": "Day 0 · First attack",
        "day": 0,
        "victim": "Victim A (synthetic)",
        "account_age": "6 years",
        "summary": (
            "At 02:14 UTC a new device resets the password minutes after a SIM "
            "swap, changes the recovery email, adds a first-ever payee and "
            "tries to drain 92% of the balance in two tranches."
        ),
        "telemetry": {
            "device": "new device, canvas-9f3ac41e, first seen today",
            "ip": "203.0.113.44 (datacenter range, new country)",
            "typing_cadence": "cadence-burst-7-2-7 (paste-like bursts)",
            "mouse_pattern": "mouse-jitter-linear",
            "session_time_utc": "02:14 (customer normally active 08:00-22:00)",
            "velocity": "14 sensitive actions in 9 minutes",
            "biometric": "failed twice, then skipped via recovery flow",
        },
        "event_log": [
            "Day -30..-1: normal salary credits, card spend, no setting changes",
            "Day 0 02:09: SIM swap completed for the registered mobile number",
            "Day 0 02:11: password reset via SMS code",
            "Day 0 02:13: recovery email changed to an unknown address",
            "Day 0 02:14: new device login, canvas-9f3ac41e",
            "Day 0 02:16: new payee added (mule-net-4417 cluster)",
            "Day 0 02:18: transfer tranche 1 requested, 55% of balance",
            "Day 0 02:21: transfer tranche 2 requested, 37% of balance",
        ],
        "transaction": {
            "payee": "first-ever payee, mule-net-4417 cluster",
            "amount": "92% of available balance in two tranches",
            "customer_history": "largest prior transfer was 4% of balance",
            "reference": "blank",
        },
        "analyst_notes": (
            "No prior fraud on this account. Customer unreachable at 02:14 UTC. "
            "Hold placed automatically pending investigation."
        ),
        "signals": {
            "device_new": 0.95, "ip_risk": 0.85, "velocity": 0.9,
            "geo_jump": 0.8, "credential_reset": 0.95, "sim_change": 1.0,
            "recovery_change": 0.95, "payee_new": 1.0, "amount_ratio": 0.95,
            "drain_pattern": 1.0, "biometric_fail": 0.9,
            "device_tenure": 0.0, "payee_self": 0.0, "biometric_pass": 0.0,
        },
        "fingerprint": dict(ATTACKER_FINGERPRINT),
        "knowledge_query": "SIM swap credential reset recovery change drain new payee mule",
    },
    {
        "id": "case-b",
        "title": "Case B — Day 23: the attacker returns",
        "short": "Day 23 · Attacker returns",
        "day": 23,
        "victim": "Victim B (synthetic, different person)",
        "account_age": "3 years",
        "summary": (
            "A different customer, a different IP, a smaller first transfer — "
            "in isolation this looks merely 'unusual'. But the device canvas, "
            "typing cadence, mouse pattern, 02:14 session time and mule "
            "network are the same trail Case A left in shared memory."
        ),
        "telemetry": {
            "device": "new device for this customer, canvas-9f3ac41e",
            "ip": "198.51.100.17 (residential proxy, new city)",
            "typing_cadence": "cadence-burst-7-2-7 (paste-like bursts)",
            "mouse_pattern": "mouse-jitter-linear",
            "session_time_utc": "02:14 (customer normally active 07:00-23:00)",
            "velocity": "8 sensitive actions in 11 minutes",
            "biometric": "not attempted; SMS code used",
        },
        "event_log": [
            "Day 20: normal card spend in home city",
            "Day 23 01:58: SIM swap completed for the registered mobile number",
            "Day 23 02:05: password reset via SMS code",
            "Day 23 02:14: new device login, canvas-9f3ac41e",
            "Day 23 02:19: new payee added (mule-net-4417 cluster)",
            "Day 23 02:24: transfer requested, 38% of balance",
        ],
        "transaction": {
            "payee": "first-ever payee, mule-net-4417 cluster",
            "amount": "38% of available balance, single tranche (probe?)",
            "customer_history": "largest prior transfer was 9% of balance",
            "reference": "'invoice 4417'",
        },
        "analyst_notes": (
            "No prior fraud on this account. Signals are moderate in isolation; "
            "nothing in this customer's own history explains the session."
        ),
        "signals": {
            "device_new": 0.8, "ip_risk": 0.45, "velocity": 0.55,
            "geo_jump": 0.5, "credential_reset": 0.8, "sim_change": 0.9,
            "recovery_change": 0.0, "payee_new": 0.9, "amount_ratio": 0.6,
            "drain_pattern": 0.45, "biometric_fail": 0.3,
            "device_tenure": 0.0, "payee_self": 0.0, "biometric_pass": 0.0,
        },
        "fingerprint": dict(ATTACKER_FINGERPRINT),
        "knowledge_query": "attacker fingerprint device canvas typing cadence mule network remember",
    },
    {
        "id": "case-c",
        "title": "Case C — Day 24: the benign lookalike",
        "short": "Day 24 · Benign lookalike",
        "day": 24,
        "victim": "Customer C (synthetic, travelling)",
        "account_age": "9 years",
        "summary": (
            "New city, a large transfer and a password reset look alarming to a "
            "signal-only view. But it is the customer's own 4-year-old device, "
            "biometrics pass first try, and the money goes to an account in "
            "the customer's own name. Memory should clear, not convict."
        ),
        "telemetry": {
            "device": "known device, canvas-51bd77aa, used for 4 years",
            "ip": "192.0.2.88 (hotel wifi, new city, matches booked travel)",
            "typing_cadence": "cadence-natural (matches customer baseline)",
            "mouse_pattern": "mouse-natural",
            "session_time_utc": "19:40 local (normal for this customer)",
            "velocity": "5 actions in 20 minutes",
            "biometric": "passed first attempt",
        },
        "event_log": [
            "Day 10: flight + hotel booked on the account card",
            "Day 24 19:31: password reset (forgotten password, biometric verified)",
            "Day 24 19:40: login from known device in travel city",
            "Day 24 19:52: transfer to own-name savings account requested",
        ],
        "transaction": {
            "payee": "account in the customer's own name, known for 5 years",
            "amount": "45% of available balance (house deposit top-up)",
            "customer_history": "similar self-transfers twice a year",
            "reference": "'deposit'",
        },
        "analyst_notes": (
            "Travel booking on file matches the new city. Customer confirmed "
            "the transfer in-app with biometrics."
        ),
        "signals": {
            "device_new": 0.05, "ip_risk": 0.7, "velocity": 0.5,
            "geo_jump": 0.9, "credential_reset": 0.6, "sim_change": 0.0,
            "recovery_change": 0.0, "payee_new": 0.0, "amount_ratio": 0.8,
            "drain_pattern": 0.15, "biometric_fail": 0.0,
            "device_tenure": 1.0, "payee_self": 1.0, "biometric_pass": 1.0,
        },
        "fingerprint": {
            "device_canvas": "canvas-51bd77aa",
            "typing_cadence": "cadence-natural",
            "mouse_pattern": "mouse-natural",
            "mule_network": "none",
            "session_hour_utc": "19:40",
            "recovery_path": "biometric-reset",
        },
        "knowledge_query": "benign travel self-transfer known device biometric false positive",
    },
    {
        # Partial-match probe: only 3 of 6 fingerprint fields repeat Case A
        # (typing cadence, mouse pattern, 02:14 session). Device, mule
        # network and recovery path are new — same attacker with fresh
        # tooling, or a copycat? Memory should escalate, not convict.
        "id": "case-d",
        "title": "Case D — Day 31: the partial trail",
        "short": "Day 31 · Partial match (3/6)",
        "day": 31,
        "victim": "Victim D (synthetic, different person)",
        "account_age": "2 years",
        "summary": (
            "A new device and a new mule cluster — but the typing cadence, "
            "mouse pattern and 02:14 session time repeat the Day 0 trail. "
            "Only 3 of 6 fingerprint fields match: shared memory should "
            "escalate this for a human, not block it outright."
        ),
        "telemetry": {
            "device": "new device for this customer, canvas-77aa10c2",
            "ip": "198.51.100.63 (residential proxy, new city)",
            "typing_cadence": "cadence-burst-7-2-7 (paste-like bursts)",
            "mouse_pattern": "mouse-jitter-linear",
            "session_time_utc": "02:14 (customer normally active 09:00-21:00)",
            "velocity": "6 sensitive actions in 14 minutes",
            "biometric": "not attempted; SMS code used",
        },
        "event_log": [
            "Day 28: normal card spend in home city",
            "Day 31 02:02: password reset via SMS code (no SIM change)",
            "Day 31 02:14: new device login, canvas-77aa10c2",
            "Day 31 02:21: new payee added (mule-net-9021 cluster)",
            "Day 31 02:27: transfer requested, 29% of balance",
        ],
        "transaction": {
            "payee": "first-ever payee, mule-net-9021 cluster",
            "amount": "29% of available balance, single tranche",
            "customer_history": "largest prior transfer was 7% of balance",
            "reference": "'consulting'",
        },
        "analyst_notes": (
            "No SIM change and no recovery-channel change. Moderate session "
            "in isolation; the behaviour pattern is the only link to Day 0."
        ),
        "signals": {
            "device_new": 0.7, "ip_risk": 0.5, "velocity": 0.5,
            "geo_jump": 0.4, "credential_reset": 0.6, "sim_change": 0.0,
            "recovery_change": 0.0, "payee_new": 0.7, "amount_ratio": 0.45,
            "drain_pattern": 0.3, "biometric_fail": 0.2,
            "device_tenure": 0.0, "payee_self": 0.0, "biometric_pass": 0.0,
        },
        "fingerprint": {
            "device_canvas": "canvas-77aa10c2",
            "typing_cadence": "cadence-burst-7-2-7",
            "mouse_pattern": "mouse-jitter-linear",
            "mule_network": "mule-net-9021",
            "session_hour_utc": "02:14",
            "recovery_path": "sms-reset-only",
        },
        "knowledge_query": "attacker fingerprint typing cadence mouse pattern session timing partial match",
    },
]

SCENARIOS = {}
for _s in _CASES:
    _s = dict(_s)
    _s["case_file"] = _case_file(_s)
    _s["synthetic"] = True
    SCENARIOS[_s["id"]] = _s


def list_scenarios():
    return [
        {"id": s["id"], "title": s["title"], "short": s["short"],
         "day": s["day"], "victim": s["victim"], "summary": s["summary"],
         "synthetic": True}
        for s in SCENARIOS.values()
    ]



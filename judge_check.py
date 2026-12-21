#!/usr/bin/env python3
"""One-command judge verification. No network, no key, synthetic data.

    python3 judge_check.py

Runs the canonical story in the published order and checks every
headline number, the governance boundary, and the live-Meko evidence
files. Exits non-zero if anything drifts.
"""
import json
import pathlib
import sys

from attackertrail.context_store import LocalContextStore
from attackertrail.engine import Engine
from attackertrail.governance import GovernanceError, governance_matrix

ROOT = pathlib.Path(__file__).parent
failures = []


def check(label, actual, expected):
    ok = actual == expected
    print(f"{'PASS' if ok else 'FAIL'}  {label}: {actual}"
          + ("" if ok else f"  (expected {expected})"))
    if not ok:
        failures.append(label)


def main():
    print("AttackerTrail judge check — synthetic data, deterministic\n")
    engine = Engine()
    a = engine.run("case-a", "shared")
    b = engine.run("case-b", "shared")
    base = engine.run("case-b", "baseline")
    c = engine.run("case-c", "shared")
    d = engine.run("case-d", "shared")
    check("Day 0 risk / decision", (a["risk_score"], a["recommendation"]),
          (80.3, "block"))
    check("Day 23 with memory risk / signs / decision",
          (b["risk_score"], b["fingerprint"]["matched_fields"],
           b["recommendation"]), (81.4, 6, "block"))
    check("Day 23 without memory risk / signs",
          (base["risk_score"], base["fingerprint"]["matched_fields"]),
          (45.1, 0))
    check("Day 24 genuine risk / decision",
          (c["risk_score"], c["recommendation"]), (13.8, "allow"))
    check("Partial match risk / signs / decision",
          (d["risk_score"], d["fingerprint"]["matched_fields"],
           d["recommendation"]), (50.9, 3, "escalate"))

    store = LocalContextStore()
    try:
        store.add_memory("trail", author="signal-scout", scope="shared")
        check("Governance: contributor blocked from shared write",
              "allowed", "denied")
    except GovernanceError:
        check("Governance: contributor blocked from shared write",
              "denied", "denied")
    print("Roles:", ", ".join(
        f"{r['actor']}={r['role']}" for r in governance_matrix()))

    for name in ("meko-cloud-evidence.json", "meko-live-evidence.json"):
        path = ROOT / "docs" / name
        ok = path.exists() and bool(json.loads(path.read_text()))
        check(f"Live Meko evidence present: docs/{name}", ok, True)
    print("\nMeko Cloud Day 23 was 78.2 Block 6/6 in Meko mode "
          "(demo mode above is 81.4) — see docs/meko-cloud-evidence.json.")
    if failures:
        print(f"\nFAILED: {failures}")
        return 1
    print("\nALL CHECKS PASS — memory is the only difference.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

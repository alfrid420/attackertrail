#!/usr/bin/env python3
"""One-command live Meko verification for AttackerTrail.

Usage (key via environment / secure entry only — never commit it):

    MEKO_API_KEY=... python3 meko_live_check.py
    # MEKO_DATAPACK_ID is optional; an "attackertrail" datapack is
    # reused or created on startup when it is unset.

What it does, against the REAL Meko datapack:
  1. Ensures a datapack exists (REST list / reuse / create).
  2. Runs Case A (Day 0, shared) then Case B (Day 23, shared).
  3. Prints mode, datapack id, and the two scores/decisions/trail match.
  4. Exits 0 only if Case B recalls the Day 0 trail (matched_fields >= 1)
     and recommends block/escalate — i.e. shared memory really round-tripped.

Without MEKO_API_KEY it prints exactly what is missing and exits 2.
It never prints the key. Synthetic data only.
"""
from __future__ import annotations

import os
import sys

from attackertrail.context_store import MekoContextStore, MekoError
from attackertrail.engine import Engine


def main() -> int:
    if not os.environ.get("MEKO_API_KEY"):
        print("MEKO_API_KEY is not set — live Meko check cannot run.")
        print("Get a free key at cloud.mekodata.ai (Settings > API Keys),")
        print("then re-run:  MEKO_API_KEY=... python3 meko_live_check.py")
        print("Demo mode needs no key:  python3 app.py")
        return 2
    try:
        store = MekoContextStore()
        ensured = store.ensure_datapack()
        print(f"mode: meko  datapack: {ensured['datapack_id']} "
              f"({ensured['source']})")
        engine = Engine(store)
        case_a = engine.run("case-a", "shared")
        print(f"Case A Day 0 : risk={case_a['risk_score']} "
              f"decision={case_a['recommendation']}")
        case_b = engine.run("case-b", "shared")
        matched = case_b.get("fingerprint", {}).get("matched_fields", 0)
        print(f"Case B Day 23: risk={case_b['risk_score']} "
              f"decision={case_b['recommendation']} trail_match={matched}/6")
    except MekoError as exc:
        print(f"Meko live check FAILED: {exc}")
        return 1
    if matched >= 1 and case_b["recommendation"] in ("block", "escalate"):
        print("PASS: shared memory round-tripped through live Meko; "
              "Day 23 recalled the Day 0 trail.")
        print("Next: paste these two lines into docs/JUDGE-REVIEW.md and "
              "docs/SUBMISSION-READY.md, then re-run the full test suite.")
        return 0
    print("FAIL: Case B did not recall the Day 0 trail from live Meko. "
          "Check datapack permissions and memory_promote/search results "
          "before claiming a live integration.")
    return 1


if __name__ == "__main__":
    sys.exit(main())

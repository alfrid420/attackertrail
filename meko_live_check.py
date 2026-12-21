#!/usr/bin/env python3
"""One-command live Meko verification for AttackerTrail (v2).

Usage (key via environment / secure entry only — never commit it, never
paste it into chat or code):

    MEKO_API_KEY=... python3 meko_live_check.py
    # MEKO_DATAPACK_ID is optional; an "attackertrail" datapack is
    # reused or created on startup when it is unset.
    # Local open-source Meko instead of Cloud:
    #   MEKO_MCP_URL=http://127.0.0.1:7777/mcp \
    #   MEKO_REST_BASE=http://127.0.0.1:7777/api/v1 python3 meko_live_check.py

What it proves, against the REAL Meko datapack (synthetic data only):
  1. Case A (Day 0) runs in a SEPARATE subprocess, so Case B recall in
     this process cannot come from in-process state — restart persistence.
  2. Case B (Day 23, shared, fresh Engine+store) recalls the Day 0 trail:
     matched_fields == 6, source_case == case-a, parse_source == text,
     decision == block.
  3. Case B baseline (no shared-memory reads) scores strictly lower and
     matches nothing — shared memory is what stops the return.
  4. Negative control: Case C (benign lookalike, shared) is allowed and
     does not match the attacker trail.
  5. Knowledge search returns a seeded playbook (knowledgebase upload
     really indexed; artifacts alone would not be searchable).
  6. Artifact round-trip via artifact_get, if the server supports it
     (reported as unsupported, not faked, when it does not).

On a real run it writes docs/meko-live-evidence.json (checks, scores,
datapack id, deployment — never the key), pass or fail. Without a key
(and no local MEKO_MCP_URL) it prints the setup steps, writes nothing,
and exits 2. It never prints the key.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import subprocess
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from attackertrail.context_store import MekoContextStore, MekoError
from attackertrail.engine import Engine

EVIDENCE_PATH = Path(__file__).resolve().parent / "docs" / "meko-live-evidence.json"
RESULT_PREFIX = "RESULT_JSON="


def _redact(text, key=None):
    """Strip the API key from any text before printing or persisting."""
    text = str(text)
    key = key if key is not None else os.environ.get("MEKO_API_KEY", "")
    if key:
        text = text.replace(key, "<redacted>")
    return text


def _summarize(case):
    fp = case.get("fingerprint") or {}
    return {
        "scenario_id": case.get("scenario_id"),
        "mode": case.get("mode"),
        "risk_score": case.get("risk_score"),
        "recommendation": case.get("recommendation"),
        "matched_fields": fp.get("matched_fields"),
        "total_fields": fp.get("total_fields"),
        "source_case": fp.get("source_case"),
        "parse_source": fp.get("parse_source"),
        "trail_status": fp.get("status"),
        "memory_id": fp.get("memory_id"),
        "promoted_memory_ids": case.get("promoted_memory_ids"),
        "conversation_id": case.get("conversation_id"),
    }


def _check(checks, name, passed, detail):
    status = "pass" if passed else "fail"
    checks.append({"name": name, "status": status, "detail": _redact(detail)})
    print(f"  [{'PASS' if passed else 'FAIL'}] {name}: {_redact(detail)}")
    return passed


def _run_case_a_only() -> int:
    """Child mode: run Case A shared, emit one RESULT_JSON line."""
    try:
        store = MekoContextStore()
        ensured = store.ensure_datapack()
        case_a = Engine(store).run("case-a", "shared")
        print(RESULT_PREFIX + json.dumps({
            "datapack_id": ensured["datapack_id"],
            "deployment": store.deployment,
            "case_a": _summarize(case_a),
        }))
        return 0
    except Exception as exc:  # child reports cleanly; parent decides
        print(_redact(f"Case A subprocess failed: {exc}"), file=sys.stderr)
        return 1


def _run_case_a_subprocess(datapack_id):
    """Run Case A in a fresh process against the same datapack."""
    env = dict(os.environ)
    env["MEKO_DATAPACK_ID"] = datapack_id
    proc = subprocess.run(
        [sys.executable, str(Path(__file__).resolve()), "--run-case-a-only"],
        capture_output=True, text=True, env=env, timeout=600,
        cwd=str(Path(__file__).resolve().parent))
    for line in proc.stdout.splitlines():
        if line.startswith(RESULT_PREFIX):
            return json.loads(line[len(RESULT_PREFIX):])
    raise MekoError(
        f"Case A subprocess exited {proc.returncode} without a result. "
        f"stderr: {_redact(proc.stderr.strip())[:500]}")


def _artifact_round_trip(store, checks):
    """Put + get an artifact; unsupported is reported, never faked."""
    marker = f"attackertrail-live-check-{uuid.uuid4().hex[:12]}"
    content = f"# AttackerTrail live check\n\nmarker: {marker}\n"
    put = store.put_artifact("attackertrail-live-check.md", content)
    digest = hashlib.sha256(content.encode("utf-8")).hexdigest()
    evidence = {"put_id": put.get("id"), "sha256": digest,
                "id_source": put.get("id_source"), "supported": False}
    try:
        got = store.get_artifact(digest)
    except MekoError as exc:
        evidence["note"] = _redact(f"artifact_get unsupported/failed: {exc}")
        checks.append({"name": "artifact round-trip", "status": "unsupported",
                       "detail": evidence["note"]})
        print(f"  [SKIP] artifact round-trip: {evidence['note']}")
        return evidence
    blob = json.dumps(got, default=str)
    decoded = ""
    if isinstance(got, dict):
        for value in got.values():
            if isinstance(value, str) and len(value) > 20:
                try:
                    decoded += base64.b64decode(value).decode(
                        "utf-8", "ignore")
                except Exception:
                    pass
    if marker in blob or marker in decoded:
        evidence["supported"] = True
        evidence["note"] = "artifact_get returned the exact marker content"
        _check(checks, "artifact round-trip", True, evidence["note"])
    elif digest in blob:
        evidence["supported"] = True
        evidence["note"] = ("artifact_get returned the content hash "
                            "(content itself not echoed)")
        _check(checks, "artifact round-trip", True, evidence["note"])
    else:
        evidence["note"] = ("artifact_get returned neither the marker nor "
                            "the hash; treating round-trip as unverified "
                            f"(raw: {blob[:200]})")
        checks.append({"name": "artifact round-trip", "status": "unsupported",
                       "detail": _redact(evidence["note"])})
        print(f"  [SKIP] artifact round-trip: {_redact(evidence['note'])}")
    return evidence


def _no_key_steps() -> int:
    print("MEKO_API_KEY is not set — live Meko check cannot run.")
    print("Steps (free tier, no credit card):")
    print("  1. Sign up at cloud.mekodata.ai.")
    print("  2. Settings > API Keys > Generate API key (shown once).")
    print("  3. Put it in the environment via secure entry — never paste")
    print("     it into chat, code, or a committed file:")
    print("       MEKO_API_KEY=... python3 meko_live_check.py")
    print("     MEKO_DATAPACK_ID is optional; an 'attackertrail' datapack")
    print("     is reused or created on startup.")
    print("  Local alternative (open-source Meko, SQLite-backed):")
    print("       MEKO_MCP_URL=http://127.0.0.1:7777/mcp \\")
    print("       MEKO_REST_BASE=http://127.0.0.1:7777/api/v1 \\")
    print("       python3 meko_live_check.py")
    print("Demo mode needs no key:  python3 app.py")
    return 2


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run-case-a-only", action="store_true",
                        help=argparse.SUPPRESS)
    parser.add_argument("--verbose", action="store_true",
                        help="re-raise exceptions with a traceback")
    args = parser.parse_args(argv)
    if args.run_case_a_only:
        return _run_case_a_only()
    if not os.environ.get("MEKO_API_KEY") \
            and not os.environ.get("MEKO_MCP_URL"):
        return _no_key_steps()

    checks = []
    evidence = {
        "tool": "meko_live_check.py v2",
        "started_at_utc": datetime.now(timezone.utc).isoformat(),
        "synthetic_data_only": True,
        "checks": checks,
    }
    try:
        store = MekoContextStore()
        ensured = store.ensure_datapack()
        evidence.update({
            "mode": "meko",
            "deployment": store.deployment,
            "mcp_url": store.mcp_url,
            "datapack_id": ensured["datapack_id"],
            "datapack_source": ensured["source"],
        })
        print(f"mode: meko  deployment: {store.deployment}  "
              f"datapack: {ensured['datapack_id']} ({ensured['source']})")

        print("Case A (Day 0) in a separate subprocess "
              "(restart-persistence proof)...")
        child = _run_case_a_subprocess(ensured["datapack_id"])
        case_a = child["case_a"]
        evidence["case_a_subprocess"] = case_a
        print(f"Case A Day 0 : risk={case_a['risk_score']} "
              f"decision={case_a['recommendation']}")
        _check(checks, "case A stopped",
               case_a["recommendation"] in ("block", "escalate"),
               f"decision={case_a['recommendation']} "
               f"risk={case_a['risk_score']}")

        # Fresh store + Engine in this process: recall must come from
        # Meko, not from anything Case A's process held in memory.
        fresh_store = MekoContextStore(datapack_id=ensured["datapack_id"])
        case_b = Engine(fresh_store).run("case-b", "shared")
        b = _summarize(case_b)
        evidence["case_b_shared"] = b
        print(f"Case B Day 23: risk={b['risk_score']} "
              f"decision={b['recommendation']} "
              f"trail_match={b['matched_fields']}/6 "
              f"source={b['source_case']} parse={b['parse_source']}")
        _check(checks, "case B matched 6/6", b["matched_fields"] == 6,
               f"matched_fields={b['matched_fields']}")
        _check(checks, "case B source is case-a",
               b["source_case"] == "case-a",
               f"source_case={b['source_case']}")
        _check(checks, "case B parse_source is text",
               b["parse_source"] == "text",
               f"parse_source={b['parse_source']} (fingerprint token block "
               "survived the Meko round-trip in memory text)")
        _check(checks, "case B decision block",
               b["recommendation"] == "block",
               f"decision={b['recommendation']}")

        baseline = Engine(fresh_store).run("case-b", "baseline")
        base = _summarize(baseline)
        evidence["case_b_baseline"] = base
        print(f"Case B baseline: risk={base['risk_score']} "
              f"decision={base['recommendation']} "
              f"trail_match={base['matched_fields']}/6")
        _check(checks, "baseline matches nothing",
               base["matched_fields"] == 0,
               f"matched_fields={base['matched_fields']}")
        _check(checks, "shared beats baseline",
               (b["risk_score"] or 0) > (base["risk_score"] or 0),
               f"shared {b['risk_score']} > baseline {base['risk_score']}")

        case_c = Engine(fresh_store).run("case-c", "shared")
        c = _summarize(case_c)
        evidence["case_c_negative_control"] = c
        print(f"Case C Day 24 (benign): risk={c['risk_score']} "
              f"decision={c['recommendation']} "
              f"trail_match={c['matched_fields']}/6")
        _check(checks, "negative control allowed",
               c["recommendation"] == "allow"
               and (c["matched_fields"] or 0) < 2,
               f"decision={c['recommendation']} "
               f"matched_fields={c['matched_fields']}")

        hits = fresh_store.search_knowledge(
            "SIM swap credential reset playbook account takeover", limit=3)
        evidence["knowledge_search"] = [
            {"id": h.get("id"), "title": h.get("title"),
             "relevance": h.get("relevance"),
             "text_head": _redact((h.get("text") or "")[:160])}
            for h in hits]
        playbook_hit = any(
            "sim" in ((h.get("title") or "") + " "
                      + (h.get("text") or "")).lower()
            or "playbook" in ((h.get("title") or "") + " "
                              + (h.get("text") or "")).lower()
            for h in hits)
        _check(checks, "knowledge search returns playbook", playbook_hit,
               f"{len(hits)} hit(s), titles="
               f"{[h.get('title') for h in hits]}")

        evidence["artifact"] = _artifact_round_trip(fresh_store, checks)
    except Exception as exc:
        if args.verbose:
            raise
        evidence["error"] = _redact(exc)
        print(f"Meko live check FAILED: {_redact(exc)}")
        _write_evidence(evidence)
        return 1

    passed = all(c["status"] != "fail" for c in checks)
    evidence["result"] = "pass" if passed else "fail"
    evidence["finished_at_utc"] = datetime.now(timezone.utc).isoformat()
    _write_evidence(evidence)
    if passed:
        print("PASS: shared memory round-tripped through live Meko across "
              "a process restart; Day 23 recalled the Day 0 trail 6/6 "
              "and blocked, baseline missed it, benign case allowed.")
        print(f"Evidence written to {EVIDENCE_PATH} (no key inside).")
        return 0
    print("FAIL: one or more live checks failed (see above and "
          f"{EVIDENCE_PATH}). If this datapack was reused after an Allow "
          "verdict disputed the trail, re-run against a fresh datapack "
          "(MEKO_DATAPACK_ID) before claiming a live integration.")
    return 1


def _write_evidence(evidence):
    """Persist evidence for a real run only; never contains the key."""
    EVIDENCE_PATH.parent.mkdir(parents=True, exist_ok=True)
    text = _redact(json.dumps(evidence, indent=2, default=str))
    EVIDENCE_PATH.write_text(text + "\n", encoding="utf-8")


if __name__ == "__main__":
    sys.exit(main())

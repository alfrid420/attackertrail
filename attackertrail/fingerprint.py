"""Attacker-fingerprint encoding that survives the memory round-trip.

Pass-2 verification found the original recall depended on
``metadata.fingerprint`` surviving ``memory_add`` -> ``memory_promote`` ->
``memory_search`` on a real Meko datapack, where promoted memories move to
the shared knowledge layer and metadata may not round-trip at all. So the
fingerprint now travels inside the memory *text* in a parseable token block,
and recall parses the text first (metadata is only a fallback):

    [attackertrail:fingerprint v=1 hash=<16 hex> status=suspected
     confidence=0.70 source=case-a origin_case=run-xxxxxxxx seq=1
     updated=<epoch> device_canvas=... typing_cadence=... mouse_pattern=...
     mule_network=... session_hour_utc=02:14 recovery_path=...]

Status lifecycle (memory-poisoning guard): a trail promoted on the Arbiter's
recommendation is ``suspected`` (confidence 0.70). Only a human Block verdict
upgrades it to ``confirmed`` (1.00); a human Allow verdict marks it
``disputed`` (0.20) and it no longer raises scores. Status changes are
appended as new shared memories carrying the same block with a higher
``seq``/``updated`` (memories are treated as immutable, as on Meko), and
recall resolves the latest status per fingerprint hash. The hash is
recomputed from the parsed fields on recall; a block whose hash does not
match its fields is ignored (tamper/poisoning guard).
"""
from __future__ import annotations

import hashlib
import json
import re

FINGERPRINT_FIELDS = (
    "device_canvas", "typing_cadence", "mouse_pattern",
    "mule_network", "session_hour_utc", "recovery_path",
)

STATUS_CONFIDENCE = {"suspected": 0.70, "confirmed": 1.00, "disputed": 0.20}

_BLOCK_RE = re.compile(r"\[attackertrail:(fingerprint|clearance)\s+([^\]]+)\]")
_KV_RE = re.compile(r"([a-z_]+)=([^\s\]]+)")


def fingerprint_hash(fp) -> str:
    """Stable dedup key for a fingerprint (field order independent)."""
    canonical = json.dumps({k: fp.get(k) for k in FINGERPRINT_FIELDS},
                           sort_keys=True)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()[:16]


def fingerprint_text(fp) -> str:
    return (
        f"attacker fingerprint device {fp['device_canvas']} typing "
        f"{fp['typing_cadence']} mouse {fp['mouse_pattern']} mule network "
        f"{fp['mule_network']} session {fp['session_hour_utc']} recovery "
        f"{fp['recovery_path']}"
    )


def fingerprint_match(a, b):
    """Field-by-field comparison; returns (matched, total, fields)."""
    fields = []
    for key in FINGERPRINT_FIELDS:
        fields.append({"field": key, "case_value": a.get(key),
                       "memory_value": (b or {}).get(key),
                       "match": a.get(key) == (b or {}).get(key)
                       and a.get(key) not in (None, "none")})
    matched = sum(1 for f in fields if f["match"])
    return matched, len(fields), fields


def fingerprint_block(fp, status, source, origin_case, seq, updated) -> str:
    """The parseable token block embedded in fingerprint memory text."""
    parts = [
        "v=1", f"hash={fingerprint_hash(fp)}", f"status={status}",
        f"confidence={STATUS_CONFIDENCE[status]:.2f}", f"source={source}",
        f"origin_case={origin_case}", f"seq={int(seq)}",
        f"updated={int(updated)}",
    ]
    parts += [f"{k}={fp[k]}" for k in FINGERPRINT_FIELDS]
    return "[attackertrail:fingerprint " + " ".join(parts) + "]"


def clearance_block(device_canvas, source, origin_case, seq, updated) -> str:
    digest = hashlib.sha256(
        f"clearance:{source}:{device_canvas}".encode("utf-8")).hexdigest()[:16]
    return ("[attackertrail:clearance v=1 "
            f"hash={digest} status=active source={source} "
            f"origin_case={origin_case} seq={int(seq)} "
            f"updated={int(updated)} device_canvas={device_canvas}]")


def parse_trail_blocks(text):
    """Parse every attackertrail token block out of memory text.

    Returns a list of dicts. Fingerprint blocks whose hash does not match
    the recomputed hash of their fields are dropped (poisoning guard).
    """
    blocks = []
    for kind, body in _BLOCK_RE.findall(text or ""):
        data = dict(_KV_RE.findall(body))
        data["kind"] = kind
        try:
            data["seq"] = int(data.get("seq", 0))
            data["updated"] = int(data.get("updated", 0))
            data["confidence"] = float(data.get("confidence", 0) or 0)
        except ValueError:
            continue
        if kind == "fingerprint":
            fp = {k: data.get(k) for k in FINGERPRINT_FIELDS}
            if not all(fp.values()):
                continue
            if data.get("hash") != fingerprint_hash(fp):
                continue  # tampered / corrupted block: never trust it
            if data.get("status") not in STATUS_CONFIDENCE:
                data["status"] = "suspected"
            data["confidence"] = STATUS_CONFIDENCE[data["status"]]
            data["fingerprint"] = fp
        blocks.append(data)
    return blocks


def trail_from_hit(hit):
    """Extract the attacker trail a search hit represents, text first.

    Returns None if the hit carries no fingerprint. ``parse_source`` is
    "text" when the token block was parsed from the memory text (the
    round-trip-proof path) and "metadata-fallback" only when no valid
    block exists but legacy metadata carries the fingerprint.
    """
    for block in parse_trail_blocks(hit.get("text", "")):
        if block["kind"] == "fingerprint":
            return {
                "hash": block["hash"], "status": block["status"],
                "confidence": block["confidence"],
                "source_case": block.get("source"),
                "origin_case": block.get("origin_case"),
                "seq": block["seq"], "updated": block["updated"],
                "fingerprint": block["fingerprint"],
                "memory_id": hit.get("id"),
                "relevance": hit.get("relevance"),
                "author": hit.get("author"),
                "parse_source": "text",
            }
    meta = hit.get("metadata") or {}
    if meta.get("type") == "attacker-fingerprint" and meta.get("fingerprint"):
        status = meta.get("status")
        if status not in STATUS_CONFIDENCE:
            status = "suspected"  # legacy "confirmed" text was unconfirmed
        return {
            "hash": meta.get("fingerprint_hash")
            or fingerprint_hash(meta["fingerprint"]),
            "status": status, "confidence": STATUS_CONFIDENCE[status],
            "source_case": meta.get("scenario_id"),
            "origin_case": meta.get("case_id"),
            "seq": int(meta.get("seq", 0) or 0), "updated": 0,
            "fingerprint": meta["fingerprint"],
            "memory_id": hit.get("id"),
            "relevance": hit.get("relevance"),
            "author": hit.get("author"),
            "parse_source": "metadata-fallback",
        }
    return None


def clearance_from_hit(hit):
    for block in parse_trail_blocks(hit.get("text", "")):
        if block["kind"] == "clearance":
            return {"hash": block["hash"], "source_case": block.get("source"),
                    "device_canvas": block.get("device_canvas"),
                    "memory_id": hit.get("id"),
                    "relevance": hit.get("relevance"),
                    "parse_source": "text"}
    meta = hit.get("metadata") or {}
    if meta.get("type") == "benign-clearance":
        return {"hash": meta.get("clearance_hash"),
                "source_case": meta.get("scenario_id"),
                "device_canvas": meta.get("device_canvas"),
                "memory_id": hit.get("id"),
                "relevance": hit.get("relevance"),
                "parse_source": "metadata-fallback"}
    return None


def resolve_trails(hits):
    """Latest status per fingerprint hash across search hits.

    A trail may appear several times (suspected original + confirmed /
    disputed status updates); a status change with the highest
    (updated, seq) wins. Same-status duplicates keep the earliest
    origin, so a re-promoted copy never rewrites where the trail was
    first saved (Day 0 stays the source). Returns {hash: trail} where
    each trail also lists ``superseded_memory_ids``.
    """
    by_hash = {}
    for hit in hits or []:
        trail = trail_from_hit(hit)
        if trail is None:
            continue
        current = by_hash.get(trail["hash"])
        if current is None:
            trail["superseded_memory_ids"] = []
            by_hash[trail["hash"]] = trail
        elif trail["status"] == current["status"]:
            if (trail["updated"], trail["seq"]) < (current["updated"],
                                                    current["seq"]):
                trail["superseded_memory_ids"] = (
                    current["superseded_memory_ids"]
                    + [current["memory_id"]])
                by_hash[trail["hash"]] = trail
            else:
                current["superseded_memory_ids"].append(trail["memory_id"])
        elif (trail["updated"], trail["seq"]) > (current["updated"],
                                                  current["seq"]):
            trail["superseded_memory_ids"] = (
                current["superseded_memory_ids"] + [current["memory_id"]])
            by_hash[trail["hash"]] = trail
        else:
            current["superseded_memory_ids"].append(trail["memory_id"])
    return by_hash


def dedupe_hits(hits):
    """Drop superseded trail/clearance copies from a hit list.

    Keeps token payloads and citations honest when a trail has status
    updates: only the latest-status memory per hash is cited/sent.
    """
    trails = resolve_trails(hits)
    keep_ids = {t["memory_id"] for t in trails.values()}
    seen_clearance = set()
    out = []
    for hit in hits or []:
        trail = trail_from_hit(hit)
        if trail is not None:
            if hit.get("id") in keep_ids:
                out.append(hit)
                keep_ids.discard(hit.get("id"))
            continue
        clearance = clearance_from_hit(hit)
        if clearance is not None and clearance.get("hash"):
            if clearance["hash"] in seen_clearance:
                continue
            seen_clearance.add(clearance["hash"])
        out.append(hit)
    return out

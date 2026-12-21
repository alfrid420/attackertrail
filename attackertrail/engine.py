"""Investigation orchestration.

One run = five agents in sequence over one shared context store:

  Signal Scout -> Identity Analyst -> Transaction Analyst -> Case Historian
  -> Risk Arbiter -> human verdict (separate API call).

Every step is recorded in a replayable decision trace with provenance:
who wrote each memory, who read it (with relevance), what was promoted from
private to shared, which playbook docs were cited, and which contradictions
the Arbiter had to resolve.

Recall robustness (Pass-2 fix): fingerprint matching never depends solely on
metadata round-tripping. Promoted trails embed a parseable token block in
the memory *text* (see fingerprint.py) and recall parses the text first.
The Historian recalls via unified ``context_search`` (Meko mode) / the
local equivalent, falling back to ``memory_search``; a knowledge-search
failure degrades to a trace note, never a failed run.

Memory-poisoning guards: promotion on the Arbiter's recommendation creates
a *suspected* trail (confidence 0.70) — only a human Block verdict confirms
it (1.00), a human Allow verdict disputes it (0.20, no score increase, and
learning downweights the fired signals). Promotions are deduplicated by
fingerprint hash, so re-running a case never duplicates the trail. One
human verdict per case run; a second is rejected (409) so learning cannot
be stacked.

Token/context measurement is computed from the *actual payload strings*
constructed for each agent step, chars/4, labelled as an estimate. Three
payloads are measured so the comparison is fair, not a strawman:
  * full-file baseline = system prompt + the FULL case file re-sent + all
    prior agents' full findings (an upper-bound siloed design);
  * siloed-slice       = system prompt + this agent's signal slice + prior
    findings (a leaner no-memory pipeline — shared memory can cost *more*
    than this; its benefit is recall quality, not token savings);
  * shared-memory      = system prompt + slice + top-k retrieved memories.
``mode`` decides whether shared memory may influence the decision. Baseline
mode = no shared-memory reads influence scoring (the Day-23 link is missed).
In Meko mode baseline runs skip store searches entirely (no quota burn), so
the shared-memory counterfactual is reported as not measured there; in demo
mode a measurement-only retrieval sizes it (agents never see it). Token
figures are run-order dependent: retrieved text and learning weights depend
on what is already in memory and which verdicts came before. Docs state the
exact order behind every published number.
"""
from __future__ import annotations

import json
import time
import uuid

from .agents import (AGENTS, AGENT_SIGNALS, clearance, detect_contradictions,
                     score_signals, verdict_for)
from .context_store import LocalContextStore
from .governance import require as _gov_require
from .fingerprint import (STATUS_CONFIDENCE, clearance_block,
                          clearance_from_hit, dedupe_hits, fingerprint_block,
                          fingerprint_hash, fingerprint_match,
                          fingerprint_text, resolve_trails)
from .scenarios import PLAYBOOK_DOCS, SCENARIOS

SYSTEM_PROMPT = (
    "You are a fraud-investigation agent. Use only the evidence provided. "
    "Cite memory ids for every claim. Score risk 0-100. Synthetic data."
)
TOP_K = 3
# Agents 1-3: cited relevant memory modestly adjusts the signal score.
MEMORY_ADJUST_MAX = 6.0    # points at 6/6 match, confirmed trail
CLEARANCE_ADJUST = -4.0    # known-device clearance memory recalled


class VerdictLockedError(RuntimeError):
    """Second human verdict on a case run (HTTP 409)."""


def _tokens(text: str) -> int:
    """Token estimate: ceil(chars / 4). Labelled as an estimate everywhere."""
    return -(-len(text) // 4)


def _best_trail(trails, fingerprint, exclude_origin=None):
    """Best-matching resolved trail for this case's fingerprint, or None."""
    best = None
    for trail in trails.values():
        if exclude_origin and trail.get("origin_case") == exclude_origin:
            continue  # never match this run's own writes
        matched, total, fields = fingerprint_match(
            fingerprint, trail["fingerprint"])
        candidate = {**trail, "matched_fields": matched,
                     "total_fields": total, "fields": fields}
        key = (matched, trail["confidence"], trail.get("relevance") or 0)
        if best is None or key > best[0]:
            best = (key, candidate)
    return best[1] if best else None


class Engine:
    def __init__(self, store=None, seeded=False):
        self.store = store or LocalContextStore()
        self.cases: dict[str, dict] = {}
        self._seeded = seeded
        # In-process trail registry (hash -> latest known trail). This is a
        # dedup/status cache only: recall itself always goes through store
        # search + text parsing, so a fresh process against a real Meko
        # datapack still recognises trails it never wrote.
        self._trails: dict[str, dict] = {}
        self._clearances: dict[str, dict] = {}
        self._seq = 0

    def _next_seq(self, after=0):
        self._seq = max(self._seq + 1, int(after or 0) + 1)
        return self._seq

    # ------------------------------------------------------------------ #
    def seed_knowledge(self):
        if self._seeded:
            return []
        seeded = []
        for doc in PLAYBOOK_DOCS:
            seeded.append(self.store.add_knowledge(doc["title"], doc["text"],
                                                   doc["tags"]))
        self._seeded = True
        return seeded

    # ------------------------------------------------------------------ #
    def run(self, scenario_id, mode="shared"):
        if scenario_id not in SCENARIOS:
            raise KeyError(f"unknown scenario: {scenario_id}")
        return self.run_scenario(SCENARIOS[scenario_id], mode=mode)

    def run_scenario(self, scenario, mode="shared"):
        """Run one scenario dict (canonical or generated, same shape).

        Generated scenarios (e.g. the synthetic cohort evaluation) carry
        their own unique ``id``/``title``/signals/fingerprint; nothing in
        the run path may assume the id exists in ``SCENARIOS``.
        """
        if mode not in ("shared", "baseline"):
            raise ValueError("mode must be 'shared' or 'baseline'")
        scenario_id = scenario["id"]
        shared = mode == "shared"
        remote = getattr(self.store, "mode", "") == "meko"
        started = time.perf_counter()
        case_id = f"run-{uuid.uuid4().hex[:8]}"
        weights = self.store.learning_weights()
        fp = scenario["fingerprint"]
        fp_hash = fingerprint_hash(fp)

        trace = []
        provenance = {"nodes": [], "edges": []}
        node_ids = set()

        def node(nid, label, kind):
            if nid and nid not in node_ids:
                node_ids.add(nid)
                provenance["nodes"].append(
                    {"id": nid, "label": label, "kind": kind})

        def edge(src, dst, label):
            provenance["edges"].append(
                {"from": src, "to": dst, "label": label})

        def event(kind, actor, summary, **extra):
            entry = {"seq": len(trace) + 1, "kind": kind, "actor": actor,
                     "summary": summary, **extra}
            trace.append(entry)
            self.store.add_trace(case_id, entry)
            return entry

        for agent in AGENTS:
            node(agent["id"], agent["name"], "agent")
        node("human-analyst", "Human Analyst", "human")
        node(case_id, scenario["title"], "case")
        event("case-opened", "engine",
              f"{scenario['title']} opened in {mode} mode "
              f"({'shared memory ON' if shared else 'BASELINE: no shared-memory reads influence scoring'}). "
              "All data synthetic.",
              scenario_id=scenario_id, mode=mode)

        try:
            conversation = self.store.create_conversation(
                f"AttackerTrail {scenario['title']} [{mode}]",
                agent_id="attackertrail")
        except Exception as exc:
            conversation = {"id": None}
            event("conversation-unavailable", "engine",
                  f"Conversation could not be created ({exc}); decision "
                  "trace is still recorded locally.")
        # Seed after the conversation exists: real Meko tools require a
        # conversation_id (verified local OSS and Cloud), including the
        # knowledgebase upload path.
        if shared:
            try:
                self.seed_knowledge()
            except Exception as exc:  # knowledge seeding must not kill a run
                self._seeded = True  # do not burn quota retrying every run
                event("knowledge-unavailable", "engine",
                      f"Playbook seeding failed ({exc}); investigation "
                      "continues without seeded knowledge.")

        agent_results = []
        prior_findings = []
        metrics_steps = []
        fingerprint_info = {"matched_fields": 0, "total_fields": 6,
                            "fields": [], "memory_id": None,
                            "source_case": None, "relevance": None,
                            "status": None, "confidence": None,
                            "hash": None, "parse_source": None}
        clearance_points, clearance_evidence = clearance(scenario["signals"])
        # Meko baseline: no searches at all, counterfactual not measured.
        counterfactual_measured = shared or not remote

        def safe_search(fn, actor, what):
            try:
                return fn()
            except Exception as exc:
                event("search-degraded", actor,
                      f"{what} failed ({exc}); continuing without it — "
                      "scoring falls back to this case's signals.")
                return None

        # ---- agents 1-3: signal slices + cited-memory adjustment ------ #
        for agent in AGENTS[:3]:
            aid = agent["id"]
            keys = AGENT_SIGNALS[aid]
            base_score, evidence = score_signals(
                scenario["signals"], keys, weights)
            slice_text = json.dumps(
                {k: scenario["signals"][k] for k in keys}, sort_keys=True)
            cited, retrieved_text, adjustment = [], "", None
            query = (f"{scenario['title']} {' '.join(keys)} "
                     f"attackertrail fingerprint {fp_hash} "
                     f"{fingerprint_text(fp)}")
            if shared:
                hits = safe_search(
                    lambda: self.store.search_memories(
                        query, limit=TOP_K, scope="shared", reader=aid),
                    aid, f"{agent['name']} shared-memory search") or []
                hits = dedupe_hits(hits)[:TOP_K]
                for hit in hits:
                    cited.append({"memory_id": hit["id"],
                                  "relevance": hit.get("relevance"),
                                  "author": hit.get("author")})
                    node(hit["id"], f"memory {hit['id']}", "memory")
                    edge(hit["id"], aid, "read")
                    event("memory-read", aid,
                          f"{agent['name']} read shared memory {hit['id']} "
                          f"(relevance {hit.get('relevance')}).",
                          memory_id=hit["id"], relevance=hit.get("relevance"))
                retrieved_text = "\n".join(h["text"] for h in hits)
                adjustment = self._memory_adjustment(
                    hits, fp, case_id)
                if adjustment:
                    event("memory-score-adjustment", aid,
                          f"{agent['name']}: {adjustment['explanation']}",
                          **{k: adjustment[k] for k in
                             ("points", "matched_fields", "status",
                              "source_case", "memory_id")})
            elif not remote:
                # Demo baseline only: measurement-only retrieval sizes the
                # shared-memory counterfactual. Agents never see it, it
                # never adjusts scores. Skipped entirely in Meko mode.
                hits = safe_search(
                    lambda: self.store.search_memories(
                        query, limit=TOP_K, scope="shared"),
                    aid, "Baseline counterfactual measurement search")
                if hits is None:
                    counterfactual_measured = False
                    hits = []
                retrieved_text = "\n".join(
                    h["text"] for h in dedupe_hits(hits)[:TOP_K])
            points = adjustment["points"] if adjustment else 0.0
            score = round(max(0.0, min(100.0, base_score + points)), 1)
            finding = (
                f"{agent['name']} score {score}/100"
                + (f" (signal score {base_score}/100, "
                   f"memory adjustment {points:+.1f})" if adjustment else "")
                + ". Evidence: " +
                ("; ".join(f"{e['label']} ({e['strength']})" for e in evidence)
                 or "no strong signals in this slice") + "."
                + (f" Memory: {adjustment['explanation']}"
                   if adjustment else ""))
            mem = self.store.add_memory(
                f"[{scenario['id']}] {finding}", author=aid, scope="private",
                tags=[scenario["id"], aid],
                metadata={"case_id": case_id, "scenario_id": scenario_id,
                          "score": score})
            node(mem["id"], f"{agent['name']} finding", "memory")
            edge(aid, mem["id"], "wrote (private)")
            event("agent-finding", aid, finding, score=score,
                  memory_id=mem["id"], scope="private", cited=cited)
            metrics_steps.append(self._measure(
                agent, scenario, slice_text, retrieved_text, prior_findings))
            prior_findings.append(finding)
            agent_results.append({
                "agent_id": aid, "name": agent["name"], "icon": agent["icon"],
                "role": agent["role"], "score": score,
                "base_score": base_score, "evidence": evidence,
                "finding": finding, "memory_id": mem["id"], "cited": cited,
                "memory_adjustment": adjustment,
            })

        # ---- agent 4: Case Historian (the memory moment) -------------- #
        historian = AGENTS[3]
        kb_hits, cited, retrieved_text = [], [], ""
        historian_hits = []
        if shared:
            historian_hits, kb_hits = self._historian_recall(
                scenario, fp, fp_hash, case_id, event, safe_search)
            for hit in kb_hits:
                node(hit["id"], (hit.get("title") or "playbook")[:42],
                     "knowledge")
                edge(hit["id"], historian["id"], "cited")
                event("knowledge-cited", historian["id"],
                      f"Case Historian cited playbook: "
                      f"\"{hit.get('title', 'knowledge')}\" "
                      f"(relevance {hit.get('relevance')}).",
                      knowledge_id=hit["id"], relevance=hit.get("relevance"))
            for hit in historian_hits[:TOP_K]:
                cited.append({"memory_id": hit["id"],
                              "relevance": hit.get("relevance"),
                              "author": hit.get("author")})
                node(hit["id"], f"memory {hit['id']}", "memory")
                edge(hit["id"], historian["id"], "recalled")
                event("memory-read", historian["id"],
                      f"Case Historian recalled shared memory {hit['id']} "
                      f"(relevance {hit.get('relevance')}) written by "
                      f"{hit.get('author')}.",
                      memory_id=hit["id"], relevance=hit.get("relevance"))
            retrieved_text = "\n".join(
                [h["text"] for h in historian_hits[:TOP_K]] +
                [h.get("text", "")[:400] for h in kb_hits])
            # Fingerprint match is parsed from memory TEXT (metadata is a
            # fallback only) and never counts this run's own writes. A
            # trail from a prior run of the same scenario DOES count and
            # is labelled as such — re-running Case A recognises itself.
            trails = resolve_trails(historian_hits)
            for trail in trails.values():
                self._trails[trail["hash"]] = trail
            best = _best_trail(trails, fp, exclude_origin=case_id)
            if best and best["matched_fields"] > 0:
                fingerprint_info = {
                    "matched_fields": best["matched_fields"],
                    "total_fields": best["total_fields"],
                    "fields": best["fields"],
                    "memory_id": best["memory_id"],
                    "source_case": best["source_case"],
                    "relevance": best["relevance"],
                    "status": best["status"],
                    "confidence": best["confidence"],
                    "hash": best["hash"],
                    "parse_source": best["parse_source"],
                }
        elif not remote:
            hits = safe_search(
                lambda: self.store.search_memories(
                    fingerprint_text(fp), limit=TOP_K, scope="shared"),
                historian["id"], "Baseline counterfactual measurement search")
            kb = safe_search(
                lambda: self.store.search_knowledge(
                    scenario["knowledge_query"], limit=2),
                historian["id"], "Baseline counterfactual knowledge search")
            if hits is None or kb is None:
                counterfactual_measured = False
            retrieved_text = "\n".join(
                [h["text"] for h in dedupe_hits(hits or [])[:TOP_K]] +
                [h.get("text", "")[:400] for h in (kb or [])])

        matched = fingerprint_info["matched_fields"]
        status = fingerprint_info["status"]
        clearance_recalled = None
        if shared:
            for hit in historian_hits:
                found = clearance_from_hit(hit)
                if found and found.get("device_canvas") == fp["device_canvas"]:
                    clearance_recalled = found
                    break
        same_scenario = fingerprint_info["source_case"] == scenario_id
        origin_phrase = (
            "a prior run of this same scenario (already in shared memory — "
            "recognised, not re-learned)" if same_scenario else
            f"{fingerprint_info['source_case']}")
        if not shared:
            historian_score = 0.0
            historian_finding = (
                "Case Historian has no shared memory in baseline mode — prior "
                "cases are invisible. Any cross-case attacker link is missed "
                "by construction.")
            event("memory-unavailable", historian["id"], historian_finding)
        elif matched >= 4 and status == "disputed":
            historian_score = 40.0
            historian_finding = (
                f"DISPUTED trail match: fingerprint matches "
                f"{matched}/{fingerprint_info['total_fields']} fields from "
                f"{origin_phrase} memory {fingerprint_info['memory_id']}, "
                "but a human Allow verdict disputed that trail. It is "
                "evidence to review, not a conviction — no score bonus.")
            event("fingerprint-disputed", historian["id"], historian_finding,
                  **{k: fingerprint_info[k] for k in
                     ("matched_fields", "total_fields", "memory_id",
                      "source_case", "status", "confidence")})
        elif matched >= 4:
            factor = 1.0 if status == "confirmed" else 0.88
            historian_score = round(
                min(100.0, 55 + 7.5 * matched) * factor, 1)
            label = ("CONFIRMED attacker recognised" if status == "confirmed"
                     else "SUSPECTED attacker recognised")
            historian_finding = (
                f"{label}: fingerprint matches "
                f"{matched}/{fingerprint_info['total_fields']} fields from "
                f"{origin_phrase} memory {fingerprint_info['memory_id']} "
                f"(trail status {status}, confidence "
                f"{fingerprint_info['confidence']:.2f}, parsed from memory "
                f"{fingerprint_info['parse_source']}). "
                + ("Same trail recognised again." if same_scenario
                   else "Same trail, new victim.")
                + ("" if status == "confirmed" else
                   " Trail was promoted on the Arbiter's recommendation and "
                   "awaits a human Block verdict to confirm it."))
            event("fingerprint-match", historian["id"], historian_finding,
                  **{k: fingerprint_info[k] for k in
                     ("matched_fields", "total_fields", "memory_id",
                      "source_case", "relevance", "status", "confidence",
                      "parse_source")})
        elif matched >= 2 and status != "disputed":
            historian_score = round(45 + 5 * matched, 1)
            historian_finding = (
                f"PARTIAL trail match: {matched}/"
                f"{fingerprint_info['total_fields']} fingerprint fields "
                f"repeat the {status} trail from {origin_phrase} memory "
                f"{fingerprint_info['memory_id']} — same attacker with new "
                "tooling, or a copycat. Escalate to a human; partial memory "
                "does not convict on its own.")
            event("fingerprint-partial", historian["id"], historian_finding,
                  **{k: fingerprint_info[k] for k in
                     ("matched_fields", "total_fields", "memory_id",
                      "source_case", "status", "confidence")})
        elif clearance_points >= 20:
            historian_score = 15.0
            historian_finding = (
                "No attacker fingerprint match in shared memory. Clearing "
                "evidence agrees: " +
                "; ".join(e["label"] for e in clearance_evidence) +
                ". This is the benign-lookalike shape — do not block."
                + (f" Shared clearance memory "
                   f"{clearance_recalled['memory_id']} for this device was "
                   "also recalled." if clearance_recalled else ""))
            event("memory-cleared", historian["id"], historian_finding,
                  clearance_points=clearance_points)
        else:
            historian_score = 35.0
            historian_finding = (
                "No prior attacker fingerprint in shared memory yet. If this "
                "case is confirmed by a human, its fingerprint must be "
                "promoted (as suspected until then) so the next victim is "
                "protected.")
            event("memory-miss", historian["id"], historian_finding)
        h_mem = self.store.add_memory(
            f"[{scenario['id']}] {historian_finding}", author=historian["id"],
            scope="private", tags=[scenario["id"], "historian"],
            metadata={"case_id": case_id, "scenario_id": scenario_id,
                      "score": historian_score})
        node(h_mem["id"], "Historian finding", "memory")
        edge(historian["id"], h_mem["id"], "wrote (private)")
        metrics_steps.append(self._measure(
            historian, scenario, json.dumps(fp, sort_keys=True),
            retrieved_text, prior_findings))
        prior_findings.append(historian_finding)
        agent_results.append({
            "agent_id": historian["id"], "name": historian["name"],
            "icon": historian["icon"], "role": historian["role"],
            "score": round(historian_score, 1),
            "evidence": clearance_evidence if clearance_points >= 20 else [],
            "finding": historian_finding, "memory_id": h_mem["id"],
            "cited": cited, "fingerprint_match": matched,
            "fingerprint_status": status,
            "clearance_points": clearance_points,
            "knowledge_cited": [{"id": h["id"], "title": h.get("title"),
                                 "relevance": h.get("relevance")}
                                for h in kb_hits],
        })

        # ---- agent 5: Risk Arbiter ------------------------------------ #
        arbiter = AGENTS[4]
        by_id = {r["agent_id"]: r for r in agent_results}
        base = (0.22 * by_id["signal-scout"]["score"] +
                0.28 * by_id["identity-analyst"]["score"] +
                0.26 * by_id["transaction-analyst"]["score"] +
                0.24 * by_id["case-historian"]["score"])
        if shared and matched >= 4:
            fingerprint_bonus = {"confirmed": 18.0, "suspected": 12.0,
                                 "disputed": 0.0}.get(status, 0.0)
        elif shared and matched >= 2:
            fingerprint_bonus = {"confirmed": 8.0, "suspected": 5.0,
                                 "disputed": 0.0}.get(status, 0.0)
        else:
            fingerprint_bonus = 0.0
        clearance_discount = min(12.0, clearance_points * 0.25)
        risk = round(max(0.0, min(
            100.0, base + fingerprint_bonus - clearance_discount)), 1)
        recommendation = verdict_for(risk)
        contradictions = detect_contradictions(agent_results)
        for c in contradictions:
            event("contradiction", arbiter["id"],
                  f"Contradiction flagged ({c['type']}): {c['summary']}",
                  contradiction=c)
        arbiter_finding = (
            f"Risk {risk}/100 → recommend {recommendation.upper()}. "
            f"Weighted evidence {base:.1f}"
            + (f" + {status}-trail fingerprint bonus {fingerprint_bonus:.0f}"
               if fingerprint_bonus else "")
            + (f" − clearance discount {clearance_discount:.1f}"
               if clearance_discount else "")
            + f". {len(contradictions)} contradiction(s) resolved explicitly. "
            "Human analyst makes the final call.")
        metrics_steps.append(self._measure(
            arbiter, scenario,
            json.dumps({r["agent_id"]: r["score"] for r in agent_results}),
            "\n".join(prior_findings[-TOP_K:]), prior_findings))
        a_mem = self.store.add_memory(
            f"[{scenario['id']}] {arbiter_finding}", author=arbiter["id"],
            scope="private", tags=[scenario["id"], "arbiter", recommendation],
            metadata={"case_id": case_id, "scenario_id": scenario_id,
                      "score": risk})
        node(a_mem["id"], "Arbiter verdict proposal", "memory")
        edge(arbiter["id"], a_mem["id"], "wrote (private)")
        event("arbiter-verdict", arbiter["id"], arbiter_finding, score=risk,
              recommendation=recommendation, memory_id=a_mem["id"])
        agent_results.append({
            "agent_id": arbiter["id"], "name": arbiter["name"],
            "icon": arbiter["icon"], "role": arbiter["role"], "score": risk,
            "evidence": [], "finding": arbiter_finding,
            "memory_id": a_mem["id"], "cited": [],
        })

        # ---- learn: promote the trail as SUSPECTED, deduplicated ------ #
        promoted = []
        fingerprint_trail = None
        if shared and recommendation in ("block", "escalate") \
                and fp["mule_network"] != "none":
            existing = self._trails.get(fp_hash)
            if existing is None:
                existing = self._find_existing_trail(fp_hash, event)
            if existing is not None:
                fingerprint_trail = {
                    "hash": fp_hash, "memory_id": existing["memory_id"],
                    "status": existing["status"],
                    "confidence": existing["confidence"],
                    "source_case": existing.get("source_case"),
                    "deduplicated": True,
                }
                node(existing["memory_id"],
                     f"★ Attacker trail ({existing['status']}, shared)",
                     "shared-memory")
                edge(arbiter["id"], existing["memory_id"],
                     "already in shared memory (deduped)")
                event("memory-deduped", arbiter["id"],
                      f"Fingerprint {fp_hash} is already in shared memory "
                      f"as {existing['memory_id']} (status "
                      f"{existing['status']}, from "
                      f"{existing.get('source_case')}) — not promoted "
                      "again. One trail per fingerprint hash.",
                      memory_id=existing["memory_id"],
                      fingerprint_hash=fp_hash, status=existing["status"])
            else:
                seq = self._next_seq()
                block = fingerprint_block(fp, "suspected", scenario_id,
                                          case_id, seq, time.time())
                fp_mem = self.store.add_memory(
                    f"Suspected attacker trail from {scenario['id']} "
                    f"(Day {scenario['day']}, {scenario['victim']}): "
                    + fingerprint_text(fp) +
                    f". Risk {risk}/100, Arbiter recommendation "
                    f"{recommendation}. Status: SUSPECTED — promoted on the "
                    "Arbiter's recommendation, awaiting a human verdict; "
                    "not yet confirmed. " + block +
                    " Remember this fingerprint for every future victim.",
                    author=arbiter["id"], scope="private",
                    tags=["attacker-fingerprint", scenario["id"],
                          fp["device_canvas"], fp["mule_network"]],
                    metadata={"type": "attacker-fingerprint",
                              "scenario_id": scenario_id, "case_id": case_id,
                              "fingerprint": fp, "fingerprint_hash": fp_hash,
                              "status": "suspected", "seq": seq})
                self.store.promote_memory(fp_mem["id"], actor=arbiter["id"])
                promoted.append(fp_mem["id"])
                fingerprint_trail = {
                    "hash": fp_hash, "memory_id": fp_mem["id"],
                    "status": "suspected",
                    "confidence": STATUS_CONFIDENCE["suspected"],
                    "source_case": scenario_id, "deduplicated": False,
                }
                self._trails[fp_hash] = {
                    **fingerprint_trail, "origin_case": case_id,
                    "seq": seq, "updated": int(time.time()),
                    "fingerprint": fp, "relevance": None,
                    "author": arbiter["id"], "parse_source": "text",
                    "superseded_memory_ids": [],
                }
                node(fp_mem["id"], "★ Suspected attacker trail (shared)",
                     "shared-memory")
                edge(arbiter["id"], fp_mem["id"], "promoted private→shared")
                event("memory-promoted", arbiter["id"],
                      f"Suspected attacker trail {fp_mem['id']} promoted "
                      "from private to SHARED memory (status suspected, "
                      "confidence 0.70 — a human Block verdict confirms it, "
                      "Allow disputes it). Every agent on every future case "
                      "can now recall this trail.",
                      memory_id=fp_mem["id"], fingerprint_hash=fp_hash,
                      status="suspected")
        if shared and recommendation == "allow":
            block = clearance_block(fp["device_canvas"], scenario_id,
                                    case_id, self._next_seq(), time.time())
            clear_hash = block.split("hash=")[1].split()[0]
            existing_clear = self._clearances.get(clear_hash) or (
                clearance_recalled if clearance_recalled and
                clearance_recalled.get("hash") == clear_hash else None)
            if existing_clear is not None:
                event("memory-deduped", arbiter["id"],
                      f"Benign clearance for device {fp['device_canvas']} "
                      f"is already in shared memory as "
                      f"{existing_clear['memory_id']} — not promoted again.",
                      memory_id=existing_clear["memory_id"])
            else:
                clear_mem = self.store.add_memory(
                    f"Benign clearance for {scenario['id']}: known device "
                    f"{fp['device_canvas']}, biometric pass, own-name "
                    "payee. Do not re-flag this pattern as an attack. "
                    + block,
                    author=arbiter["id"], scope="private",
                    tags=["benign-clearance", scenario["id"]],
                    metadata={"type": "benign-clearance",
                              "scenario_id": scenario_id, "case_id": case_id,
                              "device_canvas": fp["device_canvas"],
                              "clearance_hash": clear_hash})
                self.store.promote_memory(clear_mem["id"], actor=arbiter["id"])
                promoted.append(clear_mem["id"])
                self._clearances[clear_hash] = {
                    "hash": clear_hash, "memory_id": clear_mem["id"],
                    "source_case": scenario_id,
                    "device_canvas": fp["device_canvas"]}
                node(clear_mem["id"], "Benign clearance (shared)",
                     "shared-memory")
                edge(arbiter["id"], clear_mem["id"],
                     "promoted private→shared")
                event("memory-promoted", arbiter["id"],
                      f"Benign clearance {clear_mem['id']} promoted to "
                      "shared memory so this customer is not re-flagged.",
                      memory_id=clear_mem["id"])

        # ---- conversation turn (decision trace in the context layer) -- #
        if conversation.get("id"):
            try:
                self.store.add_conversation_message(
                    conversation["id"],
                    f"Investigate {scenario['title']} ({mode} mode)",
                    arbiter_finding, agent_id=arbiter["id"],
                    reasoning="; ".join(prior_findings))
            except Exception:
                pass  # conversation persistence must never break a run

        elapsed_ms = round((time.perf_counter() - started) * 1000, 1)
        baseline_tokens = sum(s["baseline_tokens"] for s in metrics_steps)
        shared_tokens = sum(s["shared_tokens"] for s in metrics_steps)
        slice_tokens = sum(s["siloed_slice_tokens"] for s in metrics_steps)
        savings = (round(100.0 * (1 - shared_tokens / baseline_tokens), 1)
                   if baseline_tokens else 0.0)
        savings_vs_slice = (round(100.0 * (1 - shared_tokens / slice_tokens), 1)
                            if slice_tokens else 0.0)
        case = {
            "case_id": case_id, "scenario_id": scenario_id,
            "title": scenario["title"], "day": scenario["day"],
            "victim": scenario["victim"], "summary": scenario["summary"],
            "mode": mode, "synthetic": True,
            "risk_score": risk, "recommendation": recommendation,
            "agents": agent_results, "contradictions": contradictions,
            "fingerprint": fingerprint_info,
            # Additive: this case's own fingerprint values, so a later
            # human verdict can update the trail without looking the
            # scenario up in SCENARIOS (generated scenarios are not
            # registered there). "fingerprint" above stays match info.
            "_fingerprint": dict(fp),
            "fingerprint_trail": fingerprint_trail,
            "clearance": {"points": clearance_points,
                          "evidence": clearance_evidence},
            "promoted_memory_ids": promoted,
            "trace": trace, "provenance": provenance,
            "conversation_id": conversation.get("id"),
            "metrics": {
                "baseline_tokens_est": baseline_tokens,
                "shared_tokens_est": shared_tokens,
                "siloed_slice_tokens_est": slice_tokens,
                "savings_pct_est": savings,
                "savings_vs_siloed_slice_pct_est": savings_vs_slice,
                "shared_counterfactual_measured": counterfactual_measured,
                "steps": metrics_steps,
                "elapsed_ms": elapsed_ms,
                "time_to_recognition": (
                    f"fingerprint recalled at Historian step "
                    f"(trace #{next((t['seq'] for t in trace if t['kind'] in ('fingerprint-match', 'fingerprint-partial', 'fingerprint-disputed')), '—')}) "
                    f"of {len(trace)} events, {elapsed_ms} ms total"
                    if matched >= 2 and shared else
                    "no prior-attacker recognition in this run"),
                "method": (
                    "Estimate from actual constructed payload strings, "
                    "ceil(chars/4). Full-file baseline re-sends the whole "
                    "case file + prior findings each step (upper-bound "
                    "siloed design); siloed-slice sends slice + prior "
                    "findings (leaner no-memory pipeline); shared sends "
                    "slice + top-3 retrieved memories. Figures are "
                    "run-order dependent (retrieved text and learning "
                    "weights depend on prior runs/verdicts)."
                    + ("" if counterfactual_measured else
                       " This Meko baseline run skipped store searches "
                       "entirely, so the shared figure is slice-only and "
                       "the counterfactual was not measured.")),
            },
            "human_verdict": None,
            "fired_signals": [e["signal"] for r in agent_results[:3]
                              for e in r["evidence"]],
        }
        self.cases[case_id] = case
        return case

    # ------------------------------------------------------------------ #
    def _memory_adjustment(self, hits, fp, case_id):
        """Modest score adjustment from cited relevant memory (agents 1-3).

        Only a parsed fingerprint/clearance that actually matches this
        case moves the score — mere citation relevance does not. Disputed
        trails never raise a score.
        """
        trails = resolve_trails(hits)
        for trail in trails.values():
            self._trails.setdefault(trail["hash"], trail)
        best = _best_trail(trails, fp, exclude_origin=case_id)
        points, notes = 0.0, []
        info = {"matched_fields": 0, "status": None, "source_case": None,
                "memory_id": None}
        if best and best["matched_fields"] >= 2:
            info = {"matched_fields": best["matched_fields"],
                    "status": best["status"],
                    "source_case": best["source_case"],
                    "memory_id": best["memory_id"]}
            if best["status"] == "disputed":
                notes.append(
                    f"cited memory {best['memory_id']} matches "
                    f"{best['matched_fields']}/6 fingerprint fields but the "
                    "trail is disputed by a human Allow verdict — no score "
                    "increase")
            else:
                delta = round(MEMORY_ADJUST_MAX
                              * best["matched_fields"] / 6
                              * best["confidence"], 1)
                points += delta
                notes.append(
                    f"cited {best['status']} trail {best['memory_id']} from "
                    f"{best['source_case']} matches "
                    f"{best['matched_fields']}/6 fingerprint fields "
                    f"(confidence {best['confidence']:.2f}) → {delta:+.1f}")
        for hit in hits:
            found = clearance_from_hit(hit)
            if found and found.get("device_canvas") == fp["device_canvas"]:
                points += CLEARANCE_ADJUST
                notes.append(
                    f"cited benign-clearance memory {found['memory_id']} "
                    f"for this known device → {CLEARANCE_ADJUST:+.1f}")
                if info["memory_id"] is None:
                    info.update({"status": "clearance",
                                 "source_case": found.get("source_case"),
                                 "memory_id": found["memory_id"]})
                break
        if not notes:
            return None
        return {"points": round(points, 1), **info,
                "explanation": "; ".join(notes) + "."}

    def _historian_recall(self, scenario, fp, fp_hash, case_id, event,
                          safe_search):
        """Unified context_search first, memory_search fallback.

        Knowledge failure degrades to a trace note. Returns
        (memory_hits, knowledge_hits), deduplicated by trail hash.
        """
        historian_id = AGENTS[3]["id"]
        query = (f"attackertrail fingerprint {fp_hash} "
                 f"{fingerprint_text(fp)} {scenario['knowledge_query']}")
        unified = safe_search(
            lambda: self.store.context_search(
                query, limit=8, reader=historian_id),
            historian_id,
            "Unified context_search (memory+knowledge+conversations)")
        memory_hits, kb_hits = [], []
        if unified is not None:
            for hit in unified:
                if resolve_trails([hit]) or clearance_from_hit(hit):
                    memory_hits.append(hit)  # trail, whatever bucket
                elif hit.get("kind") == "knowledge":
                    kb_hits.append(hit)
                elif hit.get("kind") in (None, "memory"):
                    memory_hits.append(hit)
                # conversation hits without a trail are not cited
            memory_hits = dedupe_hits(memory_hits)
            kb_hits = kb_hits[:2]
            for hit in kb_hits:
                hit.setdefault("title", (hit.get("text") or "Knowledge")[:80])
            trails = resolve_trails(memory_hits)
            best = _best_trail(trails, fp, exclude_origin=case_id)
            if not best or best["matched_fields"] < 2:
                # Promoted trails may live in the knowledge layer and be
                # missed by one index — double-check memory_search.
                extra = safe_search(
                    lambda: self.store.search_memories(
                        f"attackertrail fingerprint {fp_hash} "
                        f"{fingerprint_text(fp)}",
                        limit=TOP_K, scope="shared", reader=historian_id),
                    historian_id, "memory_search fallback")
                if extra:
                    known = {h["id"] for h in memory_hits}
                    memory_hits = dedupe_hits(
                        memory_hits + [h for h in extra
                                       if h["id"] not in known])
                    event("memory-search-fallback", historian_id,
                          "context_search found no matching trail; "
                          "memory_search fallback checked "
                          f"({len(extra)} hit(s)).")
                # Meko Cloud (verified live 2026-12-21): context_search
                # returns an empty knowledge_base bucket even though
                # promoted trails are in the knowledge layer and
                # knowledgebase_search finds them. Without this fallback
                # Day 23 recall misses the Day 0 trail on Cloud.
                best = _best_trail(resolve_trails(memory_hits), fp,
                                   exclude_origin=case_id)
                if not best or best["matched_fields"] < 2:
                    kb_trail = safe_search(
                        lambda: self.store.search_knowledge(
                            f"attackertrail fingerprint {fp_hash} "
                            f"{fingerprint_text(fp)}",
                            limit=5, reader=historian_id),
                        historian_id, "knowledgebase trail fallback")
                    if kb_trail:
                        known = {h["id"] for h in memory_hits}
                        trail_hits = [
                            h for h in kb_trail
                            if h["id"] not in known
                            and (resolve_trails([h])
                                 or clearance_from_hit(h))]
                        if trail_hits:
                            memory_hits = dedupe_hits(
                                memory_hits + trail_hits)
                            event("knowledge-trail-fallback", historian_id,
                                  "context_search knowledge bucket had "
                                  "no trail; knowledgebase_search "
                                  f"recalled {len(trail_hits)} promoted "
                                  "trail hit(s) from the shared "
                                  "knowledge layer.")
            if not kb_hits:
                kb = safe_search(
                    lambda: self.store.search_knowledge(
                        scenario["knowledge_query"], limit=2,
                        reader=historian_id),
                    historian_id, "Knowledge (playbook) search")
                if kb is None:
                    event("knowledge-unavailable", historian_id,
                          "Playbook knowledge search unavailable; "
                          "investigation continues without citations.")
                else:
                    kb_hits = kb[:2]
            return memory_hits, kb_hits
        # context_search failed outright: fall back to the separate searches.
        event("memory-search-fallback", historian_id,
              "context_search unavailable — falling back to memory_search "
              "+ knowledgebase search separately.")
        hits = safe_search(
            lambda: self.store.search_memories(
                f"attackertrail fingerprint {fp_hash} "
                f"{fingerprint_text(fp)}",
                limit=TOP_K, scope="shared", reader=historian_id),
            historian_id, "memory_search fallback") or []
        kb = safe_search(
            lambda: self.store.search_knowledge(
                f"attackertrail fingerprint {fp_hash} "
                f"{fingerprint_text(fp)} {scenario['knowledge_query']}",
                limit=5, reader=historian_id),
            historian_id, "Knowledge (playbook) search")
        if kb is None:
            event("knowledge-unavailable", historian_id,
                  "Playbook knowledge search unavailable; investigation "
                  "continues without citations.")
            kb = []
        # Promoted trails live in the knowledge layer on real Meko:
        # route trail-bearing knowledge hits to memory recall.
        trail_hits = [h for h in kb
                      if resolve_trails([h]) or clearance_from_hit(h)]
        kb_hits = [h for h in kb if h not in trail_hits][:2]
        return dedupe_hits(hits + trail_hits), kb_hits

    def _find_existing_trail(self, fp_hash, event):
        """Dedup check against the store (fresh process / Meko datapack)."""
        try:
            hits = self.store.context_search(
                f"attackertrail fingerprint {fp_hash}", limit=5,
                reader="risk-arbiter")
        except Exception as exc:
            event("search-degraded", "risk-arbiter",
                  f"Dedup check search failed ({exc}); in-process registry "
                  "still guards against duplicates in this process.")
            return None
        trail = resolve_trails(hits).get(fp_hash)
        if trail is None:
            # Meko Cloud context_search knowledge bucket is empty even
            # when promoted trails exist; check the knowledge layer
            # directly before promoting a duplicate.
            try:
                kb_hits = self.store.search_knowledge(
                    f"attackertrail fingerprint {fp_hash}", limit=5,
                    reader="risk-arbiter")
                trail = resolve_trails(kb_hits).get(fp_hash)
            except Exception as exc:
                event("search-degraded", "risk-arbiter",
                      f"Dedup knowledge check failed ({exc}); "
                      "in-process registry still guards against "
                      "duplicates in this process.")
        if trail is not None:
            self._trails[fp_hash] = trail
        return trail

    def _measure(self, agent, scenario, slice_text, retrieved_text,
                 prior_findings):
        baseline_payload = (SYSTEM_PROMPT + "\n" + scenario["case_file"] +
                            "\n" + "\n".join(prior_findings))
        slice_payload = (SYSTEM_PROMPT + "\n" + slice_text + "\n" +
                         "\n".join(prior_findings))
        shared_payload = (SYSTEM_PROMPT + "\n" + slice_text + "\n" +
                          retrieved_text)
        return {"agent_id": agent["id"], "name": agent["name"],
                "baseline_chars": len(baseline_payload),
                "siloed_slice_chars": len(slice_payload),
                "shared_chars": len(shared_payload),
                "baseline_tokens": _tokens(baseline_payload),
                "siloed_slice_tokens": _tokens(slice_payload),
                "shared_tokens": _tokens(shared_payload)}

    # ------------------------------------------------------------------ #
    def verdict(self, case_id, decision, note="", actor="human-analyst"):
        _gov_require(actor, "verdict")
        case = self.cases.get(case_id)
        if case is None:
            raise KeyError(f"unknown case: {case_id}")
        if decision not in ("block", "allow", "escalate"):
            raise ValueError("decision must be block, allow or escalate")
        if case["human_verdict"] is not None:
            raise VerdictLockedError(
                f"case {case_id} already has a human verdict "
                f"({case['human_verdict']['decision']}); one verdict per "
                "case run — learning is not stacked. Run the case again "
                "for a new verdict.")
        feedback = self.store.record_feedback(
            case_id, decision, case["fired_signals"], note,
            conversation_id=case.get("conversation_id"))
        transition = self._apply_trail_verdict(case, decision)
        case["human_verdict"] = {"decision": decision, "note": note,
                                 "learning": feedback,
                                 "trail_transition": transition}
        entry = {"seq": len(case["trace"]) + 1, "kind": "human-verdict",
                 "actor": "human-analyst",
                 "summary": (f"Human analyst verdict: {decision.upper()}"
                             + (f" — {note}" if note else "") +
                             f". Learning weights updated for "
                             f"{len(feedback['weights_changed'])} signal(s)"
                             + (f". {transition['summary']}"
                                if transition else "") + "."),
                 "decision": decision}
        case["trace"].append(entry)
        self.store.add_trace(case_id, entry)
        case["provenance"]["edges"].append(
            {"from": "human-analyst", "to": case_id, "label": decision})
        if case.get("conversation_id"):
            try:
                self.store.add_conversation_message(
                    case["conversation_id"],
                    f"Analyst verdict on {case['title']}",
                    f"{decision.upper()}. {note}", agent_id="human-analyst",
                    reasoning=json.dumps(feedback["weights_changed"]))
            except Exception:
                pass
        return case

    def _apply_trail_verdict(self, case, decision):
        """Block confirms the trail, Allow disputes it, Escalate leaves it.

        Status changes are appended as new shared memories carrying the
        same fingerprint token block with the new status (memories are
        immutable on Meko); recall resolves the latest status per hash.
        """
        trail = case.get("fingerprint_trail")
        if not trail:
            return None
        desired = {"block": "confirmed", "allow": "disputed"}.get(decision)
        if desired is None:
            return {"from": trail["status"], "to": trail["status"],
                    "summary": (f"Trail {trail['hash']} remains "
                                f"{trail['status']} pending a Block/Allow "
                                "verdict")}
        if desired == trail["status"]:
            return {"from": trail["status"], "to": desired,
                    "summary": (f"Trail {trail['hash']} was already "
                                f"{desired}; no duplicate status memory "
                                "written")}
        # Prefer the fingerprint stored on the case at run time; the
        # SCENARIOS lookup is only a fallback for cases built before
        # "_fingerprint" existed. Generated scenarios are not in SCENARIOS.
        fp = case.get("_fingerprint") or \
            SCENARIOS[case["scenario_id"]]["fingerprint"]
        known = self._trails.get(trail["hash"]) or {}
        seq = self._next_seq(after=known.get("seq", 0))
        block = fingerprint_block(fp, desired, trail["source_case"],
                                  case["case_id"], seq, time.time())
        verb = ("CONFIRMED by human Block verdict" if desired == "confirmed"
                else "DISPUTED by human Allow verdict")
        try:
            mem = self.store.add_memory(
                f"Attacker trail status update: fingerprint {trail['hash']} "
                f"from {trail['source_case']} is now {verb} on "
                f"{case['case_id']} (was {trail['status']}). "
                + fingerprint_text(fp) + ". " + block,
                author="human-analyst", scope="private",
                tags=["attacker-fingerprint", "trail-status", desired],
                metadata={"type": "attacker-fingerprint",
                          "scenario_id": trail["source_case"],
                          "case_id": case["case_id"], "fingerprint": fp,
                          "fingerprint_hash": trail["hash"],
                          "status": desired, "seq": seq})
            self.store.promote_memory(mem["id"], actor="human-analyst")
        except Exception as exc:
            return {"from": trail["status"], "to": trail["status"],
                    "summary": (f"Trail status update to {desired} could "
                                f"not be stored ({exc}); trail remains "
                                f"{trail['status']} in shared memory")}
        previous = trail["status"]
        trail["status"] = desired
        trail["confidence"] = STATUS_CONFIDENCE[desired]
        trail["status_memory_id"] = mem["id"]
        self._trails[trail["hash"]] = {
            **known, **trail, "memory_id": mem["id"], "seq": seq,
            "updated": int(time.time()), "fingerprint": fp,
            "origin_case": case["case_id"], "parse_source": "text",
            "relevance": None, "author": "human-analyst",
            "superseded_memory_ids": known.get("superseded_memory_ids", [])}
        return {"from": previous, "to": desired, "memory_id": mem["id"],
                "summary": (f"Trail {trail['hash']} {previous} → {desired} "
                            f"(confidence {STATUS_CONFIDENCE[desired]:.2f}) "
                            f"via shared status memory {mem['id']}"
                            + ("; learning downweights the fired signals"
                               if desired == "disputed" else ""))}

    # ------------------------------------------------------------------ #
    def export_markdown(self, case_id):
        case = self.cases.get(case_id)
        if case is None:
            raise KeyError(f"unknown case: {case_id}")
        m = case["metrics"]
        fp_info = case["fingerprint"]
        lines = [
            f"# AttackerTrail case file — {case['title']}",
            "",
            "> SYNTHETIC demo data. No real customer information.",
            "",
            f"- Case run: `{case['case_id']}` · Scenario: `{case['scenario_id']}` "
            f"· Day {case['day']} · Mode: {case['mode']}",
            f"- Victim: {case['victim']}",
            f"- Risk score: **{case['risk_score']}/100** → recommendation "
            f"**{case['recommendation'].upper()}**",
            f"- Human verdict: "
            f"{(case['human_verdict'] or {}).get('decision', 'pending')}",
            f"- Fingerprint match: {fp_info['matched_fields']}/"
            f"{fp_info['total_fields']} fields"
            + (f" from {fp_info['source_case']} memory "
               f"`{fp_info['memory_id']}` (trail status "
               f"{fp_info['status']}, confidence {fp_info['confidence']}, "
               f"parsed from memory {fp_info['parse_source']})"
               if fp_info["memory_id"] else ""),
            f"- Tokens (estimate, chars/4 of actual payloads): full-file "
            f"baseline {m['baseline_tokens_est']} · siloed-slice "
            f"{m['siloed_slice_tokens_est']} · shared-memory "
            f"{m['shared_tokens_est']} ({m['savings_pct_est']}% fewer than "
            f"full-file baseline; run-order dependent)",
            "",
            "## Agent findings (with provenance)",
        ]
        for agent in case["agents"]:
            lines.append(f"\n### {agent['name']} — {agent['score']}/100")
            lines.append(agent["finding"])
            lines.append(f"- Wrote memory: `{agent['memory_id']}` (private)")
            for cited in agent.get("cited") or []:
                lines.append(f"- Read shared memory `{cited['memory_id']}` "
                             f"(relevance {cited['relevance']}, "
                             f"author {cited['author']})")
            for kb in agent.get("knowledge_cited") or []:
                lines.append(f"- Cited knowledge: \"{kb['title']}\" "
                             f"(relevance {kb['relevance']})")
        if case["contradictions"]:
            lines += ["", "## Contradictions flagged"]
            lines += [f"- **{c['type']}**: {c['summary']}"
                      for c in case["contradictions"]]
        lines += ["", "## Decision trace (replayable)"]
        lines += [f"{t['seq']}. [{t['kind']}] {t['actor']}: {t['summary']}"
                  for t in case["trace"]]
        trail = case.get("fingerprint_trail")
        lines += ["", "## Shared-memory trail",
                  (f"Fingerprint `{trail['hash']}` · status "
                   f"**{trail['status']}** (confidence "
                   f"{trail['confidence']}) · memory `{trail['memory_id']}`"
                   + (" · deduplicated (already in shared memory)"
                      if trail["deduplicated"] else " · newly promoted")
                   if trail else "(no attacker trail for this case)"),
                  "", "## Promoted to shared memory this run",
                  ", ".join(f"`{i}`" for i in case["promoted_memory_ids"])
                  or "(none)"]
        return "\n".join(lines) + "\n"

    def export_artifact(self, case_id, fmt="md"):
        case = self.cases.get(case_id)
        if case is None:
            raise KeyError(f"unknown case: {case_id}")
        if fmt == "json":
            content = json.dumps(case, indent=2, default=str)
            filename, ctype = f"attackertrail-{case_id}.json", "application/json"
        else:
            content = self.export_markdown(case_id)
            filename, ctype = f"attackertrail-{case_id}.md", "text/markdown"
        artifact = self.store.put_artifact(filename, content, ctype)
        return content, filename, ctype, artifact

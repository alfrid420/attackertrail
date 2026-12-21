"""AttackerTrail tests — stdlib unittest only, no network.

Run:  python3 -m unittest discover -s tests -v
"""
import json
import threading
import unittest
import urllib.request

from attackertrail.agents import detect_contradictions, score_signals, verdict_for
from attackertrail.context_store import LocalContextStore, MekoContextStore, MekoError
from attackertrail.engine import Engine, VerdictLockedError
from attackertrail.fingerprint import (fingerprint_block, fingerprint_hash,
                                       parse_trail_blocks, resolve_trails)
from attackertrail.scenarios import ATTACKER_FINGERPRINT, SCENARIOS


class LocalStoreTests(unittest.TestCase):
    def setUp(self):
        self.store = LocalContextStore()

    def test_memory_add_search_relevance_and_scope(self):
        self.store.add_memory("attacker device canvas-9f3ac41e mule network",
                              author="signal-scout", scope="private",
                              tags=["fingerprint"])
        self.store.add_memory("customer likes paper statements",
                              author="risk-arbiter", scope="shared")
        hits = self.store.search_memories("canvas-9f3ac41e mule",
                                          scope="private", reader="case-historian")
        self.assertEqual(len(hits), 1)
        self.assertGreater(hits[0]["relevance"], 0.3)
        self.assertEqual(self.store.search_memories("canvas-9f3ac41e",
                                                    scope="shared"), [])
        self.assertEqual(self.store.read_log[0]["reader"], "case-historian")

    def test_promote_private_to_shared(self):
        mem = self.store.add_memory("fingerprint trail", author="risk-arbiter")
        self.assertEqual(mem["scope"], "private")
        promoted = self.store.promote_memory(mem["id"])
        self.assertEqual(promoted["scope"], "shared")
        self.assertEqual(len(self.store.search_memories(
            "fingerprint", scope="shared")), 1)
        with self.assertRaises(KeyError):
            self.store.promote_memory("mem-nope")

    def test_knowledge_conversation_artifact(self):
        doc = self.store.add_knowledge("SIM swap playbook",
                                       "SIM swap then credential reset is ATO",
                                       tags=["sim-swap"])
        hits = self.store.search_knowledge("sim swap credential")
        self.assertEqual(hits[0]["id"], doc["id"])
        conv = self.store.create_conversation("Case A", agent_id="risk-arbiter")
        self.store.add_conversation_message(conv["id"], "investigate?",
                                            "block", reasoning="evidence")
        self.assertEqual(len(self.store.conversations[conv["id"]]["messages"]), 1)
        art = self.store.put_artifact("case.md", "# case")
        self.assertEqual(len(art["sha256"]), 64)
        self.assertEqual(art["size_bytes"], 6)

    def test_learning_weights_move_and_cap(self):
        self.store.record_feedback("run-1", "block", ["sim_change"])
        self.assertGreater(self.store.learning_weights()["sim_change"], 1.0)
        for _ in range(20):
            self.store.record_feedback("run-1", "allow", ["geo_jump"])
        self.assertGreaterEqual(self.store.learning_weights()["geo_jump"], 0.70)


class AgentTests(unittest.TestCase):
    def test_scoring_bounds_and_evidence(self):
        score, evidence = score_signals(
            SCENARIOS["case-a"]["signals"],
            ["credential_reset", "sim_change", "recovery_change"])
        self.assertGreater(score, 90)
        self.assertTrue(all(e["severity"] == "high" for e in evidence))
        low, _ = score_signals(SCENARIOS["case-c"]["signals"], ["sim_change"])
        self.assertEqual(low, 0.0)

    def test_verdict_thresholds(self):
        self.assertEqual(verdict_for(85), "block")
        self.assertEqual(verdict_for(55), "escalate")
        self.assertEqual(verdict_for(20), "allow")

    def test_contradiction_detection(self):
        results = [
            {"agent_id": "signal-scout", "name": "Signal Scout", "score": 80},
            {"agent_id": "identity-analyst", "name": "Identity Analyst", "score": 20},
            {"agent_id": "transaction-analyst", "name": "Transaction Analyst", "score": 75},
            {"agent_id": "case-historian", "name": "Case Historian", "score": 15,
             "fingerprint_match": 0, "clearance_points": 30},
        ]
        types = {c["type"] for c in detect_contradictions(results)}
        self.assertIn("agent-disagreement", types)
        self.assertIn("scary-signals-but-cleared", types)


class EngineStoryTests(unittest.TestCase):
    def test_case_a_learns_and_promotes(self):
        engine = Engine()
        case = engine.run("case-a", "shared")
        self.assertEqual(case["recommendation"], "block")
        self.assertTrue(case["promoted_memory_ids"])
        shared = engine.store.search_memories("canvas-9f3ac41e mule-net-4417",
                                              scope="shared")
        self.assertTrue(any(
            (h["metadata"] or {}).get("type") == "attacker-fingerprint"
            for h in shared))

    def test_case_b_recall_only_in_shared_mode(self):
        engine = Engine()
        engine.run("case-a", "shared")
        shared_b = engine.run("case-b", "shared")
        baseline_b = engine.run("case-b", "baseline")
        self.assertEqual(shared_b["fingerprint"]["matched_fields"], 6)
        self.assertEqual(shared_b["fingerprint"]["source_case"], "case-a")
        self.assertEqual(shared_b["recommendation"], "block")
        self.assertEqual(baseline_b["fingerprint"]["matched_fields"], 0)
        self.assertNotEqual(baseline_b["recommendation"], "block")
        self.assertGreater(shared_b["risk_score"], baseline_b["risk_score"])
        # Provenance: historian cited the recalled memory.
        historian = next(a for a in shared_b["agents"]
                         if a["agent_id"] == "case-historian")
        self.assertTrue(historian["cited"])
        self.assertTrue(any(t["kind"] == "fingerprint-match"
                            for t in shared_b["trace"]))

    def test_case_b_without_case_a_has_no_false_recall(self):
        engine = Engine()
        case = engine.run("case-b", "shared")
        self.assertEqual(case["fingerprint"]["matched_fields"], 0)

    def test_case_c_benign_lookalike_not_blocked(self):
        engine = Engine()
        engine.run("case-a", "shared")
        engine.run("case-b", "shared")
        case = engine.run("case-c", "shared")
        self.assertEqual(case["recommendation"], "allow")
        self.assertLess(case["risk_score"], 45)
        self.assertEqual(case["fingerprint"]["matched_fields"], 0)
        self.assertIn("scary-signals-but-cleared",
                      {c["type"] for c in case["contradictions"]})

    def test_token_metric_shared_less_than_baseline(self):
        engine = Engine()
        for scenario in ("case-a", "case-b", "case-c"):
            case = engine.run(scenario, "shared")
            self.assertLess(case["metrics"]["shared_tokens_est"],
                            case["metrics"]["baseline_tokens_est"], scenario)
            self.assertGreater(case["metrics"]["savings_pct_est"], 0)

    def test_verdict_records_learning_and_trace(self):
        engine = Engine()
        case = engine.run("case-a", "shared")
        updated = engine.verdict(case["case_id"], "block", "confirmed ATO")
        self.assertEqual(updated["human_verdict"]["decision"], "block")
        self.assertTrue(any(t["kind"] == "human-verdict"
                            for t in updated["trace"]))
        self.assertTrue(engine.store.learning_weights())

    def test_export_markdown_and_artifact(self):
        engine = Engine()
        engine.run("case-a", "shared")
        case = engine.run("case-b", "shared")
        content, filename, ctype, artifact = engine.export_artifact(
            case["case_id"], "md")
        self.assertIn("SYNTHETIC", content)
        self.assertIn("Fingerprint match: 6/6", content)
        self.assertTrue(filename.endswith(".md"))
        self.assertEqual(len(artifact["sha256"]), 64)


class MockTransport:
    """Records requests; answers MCP initialize/tools-call + REST."""

    def __init__(self, sse=False):
        self.requests = []
        self.sse = sse

    def __call__(self, method, url, headers, body):
        payload = json.loads(body) if body else None
        self.requests.append({"method": method, "url": url,
                              "headers": headers, "payload": payload})
        if url.endswith("/mcp"):
            if payload["method"] == "initialize":
                result = {"protocolVersion": "2025-03-26",
                          "serverInfo": {"name": "meko"}}
                return self._reply(payload, result,
                                   {"Mcp-Session-Id": "sess-123"})
            if payload["method"] == "notifications/initialized":
                return 202, {}, b""
            tool = payload["params"]["name"]
            results = {
                "memory_add": {"id": "mem-remote-1"},
                "memory_search": {"memories": [
                    {"id": "mem-remote-1", "text": "attacker trail",
                     "score": 0.91,
                     "metadata": {"author": "risk-arbiter",
                                  "scope": "shared"}}]},
                "memory_promote": {"promoted": 1},
                "conversation_create": {"conversation_id": "conv-remote-1"},
                "conversation_add_message": {"ok": True},
                "knowledgebase_search": {"results": [
                    {"id": "kb-1", "text": "SIM swap playbook", "score": 0.8}]},
                "artifact_put": {"content_hash": "abc123"},
                "context_search": {
                    "memory": [],
                    "knowledge_base": {"results": [
                        {"id": "kb-trail-1", "score": 0.93,
                         "text": "Suspected attacker trail from case-a. " +
                                 fingerprint_block(
                                     ATTACKER_FINGERPRINT, "suspected",
                                     "case-a", "run-origin1", 1, 1700000000)}]},
                    "match_quality": "high"},
            }
            return self._reply(payload, {"content": [
                {"type": "text", "text": json.dumps(results[tool])}]})
        if url.endswith("/datapacks?limit=100"):
            return 200, {}, json.dumps(
                {"data": [{"datapack_id": "dp-1", "name": "attackertrail"}]}
            ).encode()
        if url.endswith("/datapacks") and method == "POST":
            return 200, {}, json.dumps(
                {"data": {"datapack_id": "dp-new", "name": "attackertrail"}}
            ).encode()
        if url.endswith("/promote-memories"):
            return 200, {}, json.dumps({"data": {"promoted": 1}}).encode()
        return 404, {}, json.dumps(
            {"data": None, "error": {"code": "nf", "message": "nope"}}).encode()

    def _reply(self, payload, result, headers=None):
        body = {"jsonrpc": "2.0", "id": payload.get("id"), "result": result}
        if self.sse:
            raw = f"event: message\ndata: {json.dumps(body)}\n\n".encode()
            return 200, headers or {}, raw
        return 200, headers or {}, json.dumps(body).encode()


class MekoClientTests(unittest.TestCase):
    def make_store(self, sse=False):
        transport = MockTransport(sse=sse)
        store = MekoContextStore(api_key="test-key", datapack_id="dp-1",
                                 transport=transport)
        return store, transport

    def test_handshake_headers_and_memory_add_payload(self):
        store, transport = self.make_store()
        mem = store.add_memory("attacker trail", author="signal-scout",
                               tags=["fingerprint"])
        self.assertEqual(mem["id"], "mem-remote-1")
        methods = [r["payload"]["method"] for r in transport.requests]
        self.assertEqual(methods, ["initialize", "notifications/initialized",
                                   "tools/call"])
        first = transport.requests[0]
        self.assertEqual(first["url"], "https://mcp.mekodata.ai/mcp")
        self.assertEqual(first["headers"]["Authorization"], "Bearer test-key")
        self.assertIn("User-Agent", first["headers"])
        call = transport.requests[2]
        self.assertEqual(call["headers"]["Mcp-Session-Id"], "sess-123")
        self.assertEqual(call["payload"]["params"]["name"], "memory_add")
        args = call["payload"]["params"]["arguments"]
        self.assertEqual(args["datapack_id"], "dp-1")
        self.assertEqual(args["agent_id"], "signal-scout")
        self.assertNotIn("scope", args)  # retired tool-level scope arg

    def test_search_promote_conversation_knowledge_artifact(self):
        store, transport = self.make_store()
        hits = store.search_memories("attacker", reader="case-historian")
        self.assertEqual(hits[0]["relevance"], 0.91)
        store.promote_memory("mem-remote-1")
        conv = store.create_conversation("Case B")
        self.assertEqual(conv["id"], "conv-remote-1")
        store.add_conversation_message(conv["id"], "q", "a", reasoning="why")
        self.assertEqual(store.search_knowledge("sim swap")[0]["id"], "kb-1")
        art = store.put_artifact("case.md", "# case")
        self.assertEqual(art["id"], "abc123")
        tools = [r["payload"]["params"]["name"] for r in transport.requests
                 if r["payload"] and r["payload"].get("method") == "tools/call"]
        self.assertEqual(tools, ["memory_search", "memory_promote",
                                 "conversation_create",
                                 "conversation_add_message",
                                 "knowledgebase_search", "artifact_put"])
        artifact_args = transport.requests[-1]["payload"]["params"]["arguments"]
        self.assertIn("content_base64", artifact_args)

    def test_sse_response_parsing(self):
        store, _ = self.make_store(sse=True)
        hits = store.search_memories("attacker")
        self.assertEqual(hits[0]["text"], "attacker trail")

    def test_rest_datapacks_and_promote(self):
        store, transport = self.make_store()
        packs = store.list_datapacks()
        self.assertEqual(packs[0]["datapack_id"], "dp-1")
        store.promote_memories_rest(["mem-remote-1"])
        last = transport.requests[-1]
        self.assertEqual(last["url"],
                         "https://api.mekodata.ai/api/v1/promote-memories")
        self.assertEqual(last["payload"],
                         {"datapack_id": "dp-1",
                          "memory_ids": ["mem-remote-1"]})

    def test_missing_key_is_clear_error_not_crash(self):
        with self.assertRaises(MekoError) as ctx:
            MekoContextStore(api_key="", datapack_id="")
        self.assertIn("MEKO_API_KEY", str(ctx.exception))



class FingerprintTextTests(unittest.TestCase):
    """Pass-2 fix 1: recall parses fingerprint tokens from memory TEXT."""

    def test_block_round_trip_and_tamper_guard(self):
        block = fingerprint_block(ATTACKER_FINGERPRINT, "suspected",
                                  "case-a", "run-x", 1, 1700000000)
        parsed = parse_trail_blocks(f"trail text {block} more")
        self.assertEqual(len(parsed), 1)
        self.assertEqual(parsed[0]["hash"],
                         fingerprint_hash(ATTACKER_FINGERPRINT))
        self.assertEqual(parsed[0]["fingerprint"], ATTACKER_FINGERPRINT)
        tampered = block.replace("canvas-9f3ac41e", "canvas-00000000")
        self.assertEqual(parse_trail_blocks(tampered), [])

    def test_recall_with_metadata_stripped(self):
        # Simulate Meko round-trip losing all metadata: hits keep text only.
        class StrippingStore(LocalContextStore):
            def search_memories(self, *a, **kw):
                hits = super().search_memories(*a, **kw)
                return [{**h, "metadata": {}, "tags": []} for h in hits]

            def context_search(self, *a, **kw):
                hits = super().context_search(*a, **kw)
                return [{**h, "metadata": {}, "tags": []} for h in hits]

        engine = Engine(store=StrippingStore())
        engine.run("case-a", "shared")
        case_b = engine.run("case-b", "shared")
        self.assertEqual(case_b["fingerprint"]["matched_fields"], 6)
        self.assertEqual(case_b["fingerprint"]["parse_source"], "text")
        self.assertEqual(case_b["fingerprint"]["status"], "suspected")
        self.assertEqual(case_b["recommendation"], "block")

    def test_context_search_failure_falls_back_to_memory_search(self):
        class NoContextStore(LocalContextStore):
            def context_search(self, *a, **kw):
                raise RuntimeError("context_search down")

        engine = Engine(store=NoContextStore())
        engine.run("case-a", "shared")
        case_b = engine.run("case-b", "shared")
        self.assertEqual(case_b["fingerprint"]["matched_fields"], 6)
        kinds = {t["kind"] for t in case_b["trace"]}
        self.assertIn("search-degraded", kinds)
        self.assertIn("memory-search-fallback", kinds)

    def test_knowledge_failure_degrades_not_crashes(self):
        class NoKnowledgeStore(LocalContextStore):
            def search_knowledge(self, *a, **kw):
                raise RuntimeError("knowledgebase down")

        engine = Engine(store=NoKnowledgeStore())
        engine.run("case-a", "shared")
        case_b = engine.run("case-b", "shared")  # must not raise / 502
        self.assertEqual(case_b["fingerprint"]["matched_fields"], 6)
        summaries = " ".join(t["summary"] for t in case_b["trace"])
        self.assertIn("knowledge", summaries.lower())
        historian = next(a for a in case_b["agents"]
                         if a["agent_id"] == "case-historian")
        self.assertEqual(historian["knowledge_cited"], [])

    def test_engine_calls_context_search_for_historian(self):
        class CountingStore(LocalContextStore):
            def __init__(self):
                super().__init__()
                self.context_calls = 0

            def context_search(self, *a, **kw):
                self.context_calls += 1
                return super().context_search(*a, **kw)

        store = CountingStore()
        engine = Engine(store=store)
        engine.run("case-a", "shared")
        self.assertGreaterEqual(store.context_calls, 1)


class TrailLifecycleTests(unittest.TestCase):
    """Pass-2 fix 2: dedup by hash; suspected -> confirmed / disputed."""

    def test_rerun_case_a_dedupes_and_historian_is_accurate(self):
        engine = Engine()
        first = engine.run("case-a", "shared")
        second = engine.run("case-a", "shared")
        self.assertTrue(first["promoted_memory_ids"])
        self.assertEqual(second["promoted_memory_ids"], [])
        self.assertTrue(second["fingerprint_trail"]["deduplicated"])
        self.assertEqual(engine.store.status()["shared_memories"], 1)
        self.assertEqual(second["fingerprint"]["matched_fields"], 6)
        historian = next(a for a in second["agents"]
                         if a["agent_id"] == "case-historian")
        self.assertIn("prior run of this same scenario", historian["finding"])
        self.assertTrue(any(t["kind"] == "memory-deduped"
                            for t in second["trace"]))

    def test_promotion_is_suspected_until_block_verdict_confirms(self):
        engine = Engine()
        case_a = engine.run("case-a", "shared")
        self.assertEqual(case_a["fingerprint_trail"]["status"], "suspected")
        shared_text = " ".join(
            h["text"] for h in engine.store.search_memories(
                "attacker trail", scope="shared"))
        self.assertIn("Suspected attacker trail", shared_text)
        self.assertNotIn("Confirmed-attacker trail", shared_text)
        updated = engine.verdict(case_a["case_id"], "block", "confirmed ATO")
        self.assertEqual(updated["fingerprint_trail"]["status"], "confirmed")
        self.assertEqual(updated["fingerprint_trail"]["confidence"], 1.0)
        case_b = engine.run("case-b", "shared")
        self.assertEqual(case_b["fingerprint"]["status"], "confirmed")
        # Confirmed trail scores higher than the suspected-only canonical.
        suspected_engine = Engine()
        suspected_engine.run("case-a", "shared")
        suspected_b = suspected_engine.run("case-b", "shared")
        self.assertGreater(case_b["risk_score"], suspected_b["risk_score"])

    def test_allow_verdict_disputes_trail_and_downweights(self):
        engine = Engine()
        case_a = engine.run("case-a", "shared")
        updated = engine.verdict(case_a["case_id"], "allow",
                                 "customer confirmed it was them")
        self.assertEqual(updated["fingerprint_trail"]["status"], "disputed")
        self.assertTrue(all(w < 1.0 for w in
                            engine.store.learning_weights().values()))
        case_b = engine.run("case-b", "shared")
        self.assertEqual(case_b["fingerprint"]["matched_fields"], 6)
        self.assertEqual(case_b["fingerprint"]["status"], "disputed")
        self.assertNotEqual(case_b["recommendation"], "block")
        self.assertIn("disputed-trail-match",
                      {c["type"] for c in case_b["contradictions"]})
        for agent in case_b["agents"][:3]:
            adj = agent["memory_adjustment"]
            self.assertTrue(adj is None or adj["points"] <= 0)

    def test_b_before_a_escalate_promotes_suspected_not_confirmed(self):
        engine = Engine()
        case_b = engine.run("case-b", "shared")
        self.assertEqual(case_b["recommendation"], "escalate")
        self.assertEqual(case_b["fingerprint_trail"]["status"], "suspected")
        case_a = engine.run("case-a", "shared")
        self.assertEqual(case_a["fingerprint"]["matched_fields"], 6)
        self.assertEqual(case_a["fingerprint"]["status"], "suspected")
        self.assertEqual(case_a["fingerprint"]["source_case"], "case-b")

    def test_latest_status_wins_in_resolution(self):
        hits = [
            {"id": "m1", "relevance": 0.9, "text": fingerprint_block(
                ATTACKER_FINGERPRINT, "suspected", "case-a", "run-1", 1,
                1700000000)},
            {"id": "m2", "relevance": 0.8, "text": fingerprint_block(
                ATTACKER_FINGERPRINT, "confirmed", "case-a", "run-1", 2,
                1700000100)},
        ]
        trails = resolve_trails(hits)
        self.assertEqual(len(trails), 1)
        trail = next(iter(trails.values()))
        self.assertEqual(trail["status"], "confirmed")
        self.assertEqual(trail["superseded_memory_ids"], ["m1"])


class VerdictLockTests(unittest.TestCase):
    """Pass-2 fix 3: one verdict per case run."""

    def test_second_verdict_rejected_learning_not_stacked(self):
        engine = Engine()
        case = engine.run("case-a", "shared")
        engine.verdict(case["case_id"], "block")
        weights_after_first = engine.store.learning_weights()
        trace_len = len(case["trace"])
        with self.assertRaises(VerdictLockedError):
            engine.verdict(case["case_id"], "block")
        self.assertEqual(engine.store.learning_weights(), weights_after_first)
        self.assertEqual(len(case["trace"]), trace_len)


class BaselineAndAdjustmentTests(unittest.TestCase):
    """Pass-2 fixes 4-6: baseline quota, agent adjustment, partial case."""

    def test_meko_baseline_skips_store_searches_entirely(self):
        class FakeMekoStore(LocalContextStore):
            mode = "meko"

            def __init__(self):
                super().__init__()
                self.search_calls = 0

            def search_memories(self, *a, **kw):
                self.search_calls += 1
                return super().search_memories(*a, **kw)

            def search_knowledge(self, *a, **kw):
                self.search_calls += 1
                return super().search_knowledge(*a, **kw)

            def context_search(self, *a, **kw):
                self.search_calls += 1
                return super().context_search(*a, **kw)

        store = FakeMekoStore()
        engine = Engine(store=store)
        case = engine.run("case-b", "baseline")
        self.assertEqual(store.search_calls, 0)
        self.assertFalse(case["metrics"]["shared_counterfactual_measured"])
        self.assertEqual(case["fingerprint"]["matched_fields"], 0)

    def test_agents_1_to_3_memory_adjustment(self):
        engine = Engine()
        engine.run("case-a", "shared")
        shared_b = engine.run("case-b", "shared")
        baseline_b = engine.run("case-b", "baseline")
        for shared_agent, baseline_agent in zip(shared_b["agents"][:3],
                                                baseline_b["agents"][:3]):
            adj = shared_agent["memory_adjustment"]
            self.assertIsNotNone(adj)
            self.assertGreater(adj["points"], 0)
            self.assertEqual(adj["matched_fields"], 6)
            self.assertAlmostEqual(
                shared_agent["score"] - baseline_agent["score"],
                adj["points"], places=1)
            self.assertIsNone(baseline_agent["memory_adjustment"])
        self.assertTrue(any(t["kind"] == "memory-score-adjustment"
                            for t in shared_b["trace"]))

    def test_partial_match_case_d_escalates_not_blocks(self):
        engine = Engine()
        engine.run("case-a", "shared")
        case_d = engine.run("case-d", "shared")
        self.assertEqual(case_d["fingerprint"]["matched_fields"], 3)
        self.assertEqual(case_d["recommendation"], "escalate")
        self.assertIn("partial-fingerprint-match",
                      {c["type"] for c in case_d["contradictions"]})
        alone = Engine().run("case-d", "shared")
        self.assertEqual(alone["fingerprint"]["matched_fields"], 0)
        self.assertEqual(alone["recommendation"], "allow")

    def test_fair_token_metrics_present(self):
        engine = Engine()
        case = engine.run("case-a", "shared")
        metrics = case["metrics"]
        self.assertIn("siloed_slice_tokens_est", metrics)
        self.assertLess(metrics["siloed_slice_tokens_est"],
                        metrics["baseline_tokens_est"])
        self.assertIn("run-order dependent", metrics["method"])


class MekoFixTests(unittest.TestCase):
    def make_store(self, datapack_id="dp-1"):
        transport = MockTransport()
        store = MekoContextStore(api_key="test-key",
                                 datapack_id=datapack_id,
                                 transport=transport)
        return store, transport

    def test_context_search_normalizes_buckets_and_text_trail(self):
        store, transport = self.make_store()
        hits = store.context_search("attacker fingerprint",
                                    reader="case-historian")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["kind"], "knowledge")
        self.assertIsNone(hits[0]["scope"])  # metadata did not round-trip
        trails = resolve_trails(hits)
        self.assertEqual(len(trails), 1)
        self.assertEqual(next(iter(trails.values()))["parse_source"], "text")
        tools = [r["payload"]["params"]["name"] for r in transport.requests
                 if r["payload"] and r["payload"].get("method") == "tools/call"]
        self.assertEqual(tools, ["context_search"])

    def test_scope_filter_never_leaks_known_private(self):
        class PrivateOnlyTransport(MockTransport):
            def __call__(self, method, url, headers, body):
                payload = json.loads(body) if body else None
                if url.endswith("/mcp") and payload.get("method") == "tools/call" \
                        and payload["params"]["name"] == "memory_search":
                    self.requests.append({"method": method, "url": url,
                                          "headers": headers,
                                          "payload": payload})
                    return self._reply(payload, {"content": [
                        {"type": "text", "text": json.dumps({"memories": [
                            {"id": "p1", "text": "private finding",
                             "score": 0.9,
                             "metadata": {"scope": "private"}}]})}]})
                return super().__call__(method, url, headers, body)

        store = MekoContextStore(api_key="test-key", datapack_id="dp-1",
                                 transport=PrivateOnlyTransport())
        self.assertEqual(
            store.search_memories("finding", scope="shared"), [])

    def test_ensure_datapack_reuses_existing_and_noops_when_set(self):
        store, transport = self.make_store(datapack_id="")
        ensured = store.ensure_datapack()
        self.assertEqual(ensured["datapack_id"], "dp-1")
        self.assertTrue(ensured["reused"])
        calls_before = len(transport.requests)
        again = store.ensure_datapack()  # now set: no network call
        self.assertEqual(again["source"], "MEKO_DATAPACK_ID")
        self.assertEqual(len(transport.requests), calls_before)


class HttpApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        import app as app_module
        cls.app = app_module
        cls.server = app_module.make_server(port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def request(self, path, body=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json"},
            method="POST" if body is not None else "GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, resp.headers, resp.read()

    def test_full_api_story(self):
        status, _, raw = self.request("/api/status")
        self.assertEqual(status, 200)
        self.assertIn(json.loads(raw)["mode"], ("demo", "meko"))

        _, _, raw = self.request("/api/scenarios")
        self.assertEqual(len(json.loads(raw)["scenarios"]), 4)

        self.request("/api/reset", {})
        _, _, raw = self.request("/api/run", {"scenario_id": "case-a",
                                              "mode": "shared"})
        case_a = json.loads(raw)
        self.assertEqual(case_a["recommendation"], "block")

        _, _, raw = self.request("/api/run", {"scenario_id": "case-b",
                                              "mode": "shared"})
        case_b = json.loads(raw)
        self.assertEqual(case_b["fingerprint"]["matched_fields"], 6)

        _, _, raw = self.request(f"/api/case/{case_b['case_id']}")
        self.assertEqual(json.loads(raw)["case_id"], case_b["case_id"])

        _, _, raw = self.request("/api/verdict",
                                 {"case_id": case_b["case_id"],
                                  "decision": "block", "note": "same trail"})
        self.assertEqual(json.loads(raw)["human_verdict"]["decision"], "block")

        # Second verdict on the same case run -> clean 409, no stacking.
        import urllib.error
        try:
            self.request("/api/verdict",
                         {"case_id": case_b["case_id"],
                          "decision": "block", "note": "again"})
            self.fail("second verdict should return HTTP 409")
        except urllib.error.HTTPError as exc:
            self.assertEqual(exc.code, 409)
            self.assertIn("already has a human verdict",
                          json.loads(exc.read())["error"])

        status, headers, raw = self.request(
            f"/api/export/{case_b['case_id']}?format=md")
        self.assertEqual(status, 200)
        self.assertIn(b"SYNTHETIC", raw)
        self.assertIn("attachment", headers["Content-Disposition"])

        status, _, raw = self.request("/")
        self.assertEqual(status, 200)
        self.assertIn(b"AttackerTrail", raw)


class ServerHardeningTests(unittest.TestCase):
    """Judge-proofing: health check, input validation, security headers."""

    @classmethod
    def setUpClass(cls):
        import app as app_module
        cls.server = app_module.make_server(port=0)
        cls.port = cls.server.server_address[1]
        cls.thread = threading.Thread(target=cls.server.serve_forever,
                                      daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()

    def raw(self, path, data=None, method=None):
        url = f"http://127.0.0.1:{self.port}{path}"
        req = urllib.request.Request(
            url, data=data,
            headers={"Content-Type": "application/json"},
            method=method or ("POST" if data is not None else "GET"))
        try:
            with urllib.request.urlopen(req, timeout=10) as resp:
                return resp.status, resp.headers, resp.read()
        except urllib.error.HTTPError as exc:
            return exc.code, exc.headers, exc.read()

    def test_health_endpoint(self):
        status, headers, raw = self.raw("/api/health")
        self.assertEqual(status, 200)
        body = json.loads(raw)
        self.assertTrue(body["ok"])
        self.assertTrue(body["synthetic_data"])
        self.assertEqual(headers["X-Content-Type-Options"], "nosniff")

    def test_non_object_json_body_is_400_not_500(self):
        status, _, raw = self.raw("/api/run", data=b'["case-a"]')
        self.assertEqual(status, 400)
        self.assertIn("JSON object", json.loads(raw)["error"])

    def test_invalid_json_is_400(self):
        status, _, _ = self.raw("/api/run", data=b"{not json")
        self.assertEqual(status, 400)

    def test_oversized_body_is_400(self):
        status, _, raw = self.raw("/api/run", data=b"x" * (70 * 1024))
        self.assertEqual(status, 400)
        self.assertIn("too large", json.loads(raw)["error"])

    def test_head_health(self):
        status, _, raw = self.raw("/api/health", method="HEAD")
        self.assertEqual(status, 200)


class MekoLiveCheckTests(unittest.TestCase):
    def test_no_key_exits_2_with_instructions(self):
        import os
        import subprocess
        import sys
        env = {k: v for k, v in os.environ.items()
               if k not in ("MEKO_API_KEY", "MEKO_DATAPACK_ID")}
        proc = subprocess.run([sys.executable, "meko_live_check.py"],
                              capture_output=True, text=True, env=env,
                              timeout=30)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("MEKO_API_KEY is not set", proc.stdout)


if __name__ == "__main__":
    unittest.main()

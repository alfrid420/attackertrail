"""Meko-path tests: mock transport only, no network, no real key.

Covers the audit fixes: knowledgebase presigned upload (searchable
playbooks), shared-feedback promotion, fail-closed ids, wide-fetch
filtering/dedupe, structuredContent parsing, env endpoint overrides
(local OSS), 429/5xx retry without quota retry, session-loss
re-initialize, and the live-check no-key exit. Canonical demo scores are
pinned here too so Meko work can never silently move local mode.
"""
import base64
import hashlib
import json
import os
import subprocess
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from attackertrail.context_store import (  # noqa: E402
    LocalContextStore, MekoContextStore, MekoError, store_from_env)
from attackertrail.engine import Engine  # noqa: E402

ROOT = os.path.join(os.path.dirname(__file__), "..")


class FakeTransport:
    """Scriptable MCP/REST/presigned transport. Records every request.

    ``tools`` maps tool name -> result dict, or callable(args) -> result,
    or callable(args, transport) for stateful replies. A result may be a
    full MCP result envelope (content/structuredContent/isError) or a bare
    payload, which is wrapped as JSON text content. ``raw_hook`` may
    intercept any request first: return (status, headers, body) or None.
    """

    def __init__(self, tools=None, raw_hook=None):
        self.requests = []
        self.tools = tools or {}
        self.raw_hook = raw_hook

    def tool_calls(self, name=None):
        calls = [r["payload"]["params"] for r in self.requests
                 if r["payload"] and r["payload"].get("method") == "tools/call"]
        if name:
            calls = [c for c in calls if c["name"] == name]
        return calls

    def tool_names(self):
        return [c["name"] for c in self.tool_calls()]

    def __call__(self, method, url, headers, body):
        payload = None
        if body:
            try:
                payload = json.loads(body)
            except (ValueError, UnicodeDecodeError):
                payload = None
        self.requests.append({"method": method, "url": url,
                              "headers": dict(headers), "body": body,
                              "payload": payload})
        if self.raw_hook:
            hooked = self.raw_hook(method, url, headers, body, self)
            if hooked is not None:
                return hooked
        if url.endswith("/mcp"):
            rpc_method = payload["method"]
            if rpc_method == "initialize":
                return self._reply(payload, {"protocolVersion": "2025-03-26"},
                                   {"Mcp-Session-Id": "sess-1"})
            if rpc_method == "notifications/initialized":
                return 202, {}, b""
            name = payload["params"]["name"]
            handler = self.tools.get(name, {})
            result = handler(payload["params"]["arguments"], self) \
                if callable(handler) else handler
            if isinstance(result, dict) and (
                    "content" in result or "structuredContent" in result
                    or "isError" in result):
                return self._reply(payload, result)
            return self._reply(payload, {"content": [
                {"type": "text", "text": json.dumps(result)}]})
        return 404, {}, json.dumps(
            {"data": None,
             "error": {"code": "nf", "message": "nope"}}).encode()

    @staticmethod
    def _reply(payload, result, headers=None):
        body = {"jsonrpc": "2.0", "id": payload.get("id"), "result": result}
        return 200, headers or {}, json.dumps(body).encode()


def make_store(tools=None, raw_hook=None, **kwargs):
    transport = FakeTransport(tools=tools, raw_hook=raw_hook)
    kwargs.setdefault("sleeper", lambda _delay: None)
    store = MekoContextStore(api_key="test-key", datapack_id="dp-1",
                             transport=transport, **kwargs)
    return store, transport


class FeedbackPromotionTests(unittest.TestCase):
    def test_record_feedback_promotes_to_shared(self):
        store, transport = make_store(
            {"memory_add": {"id": "mem-fb-1"}, "memory_promote": {"ok": True}})
        record = store.record_feedback("run-1", "block", ["sim_change"],
                                       note="confirmed")
        self.assertEqual(transport.tool_names(),
                         ["memory_add", "memory_promote"])
        promote_args = transport.tool_calls("memory_promote")[0]["arguments"]
        self.assertEqual(promote_args["memory_ids"], ["mem-fb-1"])
        self.assertEqual(promote_args["agent_id"], "human-analyst")
        add_args = transport.tool_calls("memory_add")[0]["arguments"]
        # Meko Cloud requires metadata as a JSON string (verified live).
        self.assertEqual(json.loads(add_args["metadata"])["scope"], "shared")
        self.assertNotIn("scope", add_args)  # retired tool-level scope arg
        self.assertTrue(record["promoted"])
        self.assertEqual(record["memory_id"], "mem-fb-1")
        self.assertGreater(store.learning_weights()["sim_change"], 1.0)

    def test_add_memory_shared_scope_promotes_private_does_not(self):
        store, transport = make_store(
            {"memory_add": {"id": "m1"}, "memory_promote": {"ok": True}})
        store.add_memory("private finding", author="signal-scout")
        self.assertEqual(transport.tool_names(), ["memory_add"])
        mem = store.add_memory("shared verdict", author="human-analyst",
                               scope="shared")
        self.assertEqual(transport.tool_names(),
                         ["memory_add", "memory_add", "memory_promote"])
        self.assertTrue(mem["promoted"])

    def test_feedback_weights_not_applied_when_write_fails(self):
        store, _ = make_store({"memory_add": {}})  # no id -> fail closed
        with self.assertRaises(MekoError):
            store.record_feedback("run-1", "block", ["sim_change"])
        self.assertEqual(store.learning_weights(), {})


class FailClosedIdTests(unittest.TestCase):
    def test_add_memory_without_id_raises(self):
        store, _ = make_store({"memory_add": {"stored": True}})
        with self.assertRaises(MekoError) as ctx:
            store.add_memory("trail", author="risk-arbiter")
        self.assertIn("no memory id", str(ctx.exception))

    def test_add_memory_id_shape_variants(self):
        variants = [
            {"memory_id": "a"},
            {"data": {"id": "b"}},
            {"data": {"memory": {"id": "c"}}},
            {"memories": [{"id": "d"}]},
            {"ids": ["e"]},
            {"structuredContent": {"data": {"memory_id": "f"}}},
            {"text": "Memory added with id: mem-text-7"},
        ]
        for variant in variants:
            store, _ = make_store({"memory_add": variant})
            mem = store.add_memory("trail", author="risk-arbiter")
            self.assertIn(mem["id"], list("abcdef") + ["mem-text-7"])

    def test_create_conversation_without_id_raises(self):
        store, _ = make_store({"conversation_create": {"title": "x"}})
        with self.assertRaises(MekoError):
            store.create_conversation("Case B")

    def test_put_artifact_computed_hash_is_labelled(self):
        store, _ = make_store({"artifact_put": {"stored": True}})
        art = store.put_artifact("case.md", "# case")
        self.assertEqual(art["id"], hashlib.sha256(b"# case").hexdigest())
        self.assertEqual(art["id_source"], "computed-sha256")

    def test_artifact_round_trip_get_by_hash(self):
        digest = hashlib.sha256(b"# case").hexdigest()
        store, transport = make_store({
            "artifact_put": {"content_hash": digest},
            "artifact_get": {"content_hash": digest, "text": "# case"}})
        art = store.put_artifact("case.md", "# case")
        self.assertEqual(art["id_source"], "server")
        got = store.get_artifact(art["sha256"])
        self.assertEqual(got["text"], "# case")
        args = transport.tool_calls("artifact_get")[0]["arguments"]
        self.assertEqual(args["content_hash"], digest)


class WideFetchTests(unittest.TestCase):
    def test_search_memories_wide_fetch_scope_filter_dedupe_cut(self):
        hits = ([{"id": f"priv-{i}", "text": "private finding", "score": 0.99,
                  "metadata": {"scope": "private"}} for i in range(5)]
                + [{"id": "shared-1", "text": "trail one", "score": 0.9,
                    "metadata": {"scope": "shared"}},
                   {"id": "shared-1", "text": "trail one dup", "score": 0.89,
                    "metadata": {"scope": "shared"}},
                   {"id": "shared-2", "text": "trail two", "score": 0.8,
                    "metadata": {"scope": "shared"}},
                   {"id": "shared-3", "text": "trail three", "score": 0.7,
                    "metadata": {"scope": "shared"}}])
        store, transport = make_store({"memory_search": {"memories": hits}})
        found = store.search_memories("trail", limit=3, scope="shared",
                                      reader="case-historian")
        args = transport.tool_calls("memory_search")[0]["arguments"]
        self.assertEqual(args["limit"], 20)  # wide fetch, then cut
        self.assertEqual([h["id"] for h in found],
                         ["shared-1", "shared-2", "shared-3"])

    def test_context_search_wide_fetch_dedupes_across_buckets(self):
        trail = {"id": "t1", "text": "attacker trail", "score": 0.9}
        store, transport = make_store({"context_search": {
            "memory": {"results": [trail]},
            "knowledge_base": {"documents": [dict(trail),
                                             {"id": "kb-1",
                                              "text": "playbook",
                                              "score": 0.8}]},
            "conversation": {"chunks": [{"id": "c1", "text": "turn",
                                         "score": 0.5}]},
            "match_quality": "high", "agent_hint": "none missing"}})
        hits = store.context_search("trail", limit=8, reader="case-historian")
        args = transport.tool_calls("context_search")[0]["arguments"]
        self.assertEqual(args["limit"], 20)
        self.assertEqual([h["id"] for h in hits], ["t1", "kb-1", "c1"])
        self.assertEqual(hits[0]["kind"], "memory")
        self.assertEqual(hits[1]["kind"], "knowledge")
        self.assertEqual(hits[2]["kind"], "conversation")
        self.assertTrue(all(h["match_quality"] == "high" for h in hits))
        self.assertTrue(all(h["agent_hint"] == "none missing" for h in hits))

    def test_context_search_knowledge_hits_survive_limit_cut(self):
        # Meko Cloud: promoted trails are knowledge hits with relevance
        # 0.0; private findings fill memory with higher scores. The cut
        # must reserve slots or every trail is discarded.
        memory = [{"id": f"m{i}", "text": f"finding {i}",
                   "score": 0.9 - i * 0.01} for i in range(20)]
        store, _ = make_store({"context_search": {
            "results": {
                "memory": memory,
                "knowledge_base": [{"id": "trail-1",
                                    "text": "promoted trail",
                                    "score": 0.0}],
                "conversation": {"hits": [], "thread": []}}}})
        hits = store.context_search("trail", limit=8, reader="historian")
        self.assertEqual(len(hits), 8)
        self.assertIn("trail-1", [h["id"] for h in hits])

    def test_search_knowledge_wide_fetch_and_title(self):
        store, transport = make_store({"knowledgebase_search": {"results": [
            {"id": "kb-1", "text": "SIM swap playbook", "score": 0.8,
             "title": "ATO Playbook"},
            {"id": "kb-1", "text": "SIM swap playbook", "score": 0.8}]}})
        hits = store.search_knowledge("sim swap", limit=3)
        args = transport.tool_calls("knowledgebase_search")[0]["arguments"]
        self.assertEqual(args["limit"], 20)
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["kind"], "knowledge")
        self.assertEqual(hits[0]["title"], "ATO Playbook")


class StructuredContentTests(unittest.TestCase):
    def test_structured_content_preferred_over_text(self):
        store, _ = make_store({"memory_search": {
            "structuredContent": {"memories": [
                {"id": "s1", "text": "structured trail", "score": 0.9,
                 "author": "risk-arbiter",
                 "created_at": "2026-12-19T00:00:00Z",
                 "metadata": {"scope": "shared"}}]},
            "content": [{"type": "text", "text": json.dumps(
                {"memories": [{"id": "t1", "text": "text trail"}]})}]}})
        hits = store.search_memories("trail", scope="shared")
        self.assertEqual([h["id"] for h in hits], ["s1"])
        self.assertEqual(hits[0]["author"], "risk-arbiter")
        self.assertEqual(hits[0]["created_at"], "2026-12-19T00:00:00Z")

    def test_normalize_preserves_provenance_fields(self):
        hits = MekoContextStore._normalize_hits({
            "data": {"knowledge_base": {"chunks": [
                {"chunk_id": "ch-1", "chunk": "playbook chunk",
                 "similarity": 0.77, "agent_id": "case-historian",
                 "createdAt": "2026-12-20T00:00:00Z",
                 "document": {"id": "doc-1", "title": "ATO Playbook"},
                 "metadata": json.dumps({"scope": "shared"})}]}},
            "match_quality": "medium", "agent_hint": "add device history"})
        self.assertEqual(len(hits), 1)
        hit = hits[0]
        self.assertEqual(hit["kind"], "knowledge")
        self.assertEqual(hit["text"], "playbook chunk")
        self.assertEqual(hit["document_id"], "doc-1")
        self.assertEqual(hit["title"], "ATO Playbook")
        self.assertEqual(hit["author"], "case-historian")
        self.assertEqual(hit["created_at"], "2026-12-20T00:00:00Z")
        self.assertEqual(hit["relevance"], 0.77)
        self.assertEqual(hit["scope"], "shared")
        self.assertEqual(hit["match_quality"], "medium")
        self.assertEqual(hit["agent_hint"], "add device history")


class EnvOverrideTests(unittest.TestCase):
    def test_store_from_env_honours_endpoint_overrides(self):
        env = {"MEKO_API_KEY": "k", "MEKO_DATAPACK_ID": "dp-9",
               "MEKO_MCP_URL": "http://127.0.0.1:7777/mcp",
               "MEKO_REST_BASE": "http://127.0.0.1:7777/api/v1"}
        with mock.patch.dict(os.environ, env, clear=False):
            store = store_from_env()
        self.assertIsInstance(store, MekoContextStore)
        self.assertEqual(store.mcp_url, "http://127.0.0.1:7777/mcp")
        self.assertEqual(store.rest_base, "http://127.0.0.1:7777/api/v1")
        self.assertTrue(store.is_local)
        self.assertIn("SQLite", store.status()["deployment"])
        self.assertIn("not YugabyteDB", store.status()["deployment"])

    def test_local_oss_without_key_and_no_auth_header(self):
        env = {"MEKO_MCP_URL": "http://127.0.0.1:7777/mcp",
               "MEKO_REST_BASE": "http://127.0.0.1:7777/api/v1"}
        clean = {k: v for k, v in os.environ.items()
                 if k not in ("MEKO_API_KEY", "MEKO_DATAPACK_ID")}
        with mock.patch.dict(os.environ, {**clean, **env}, clear=True):
            store = store_from_env()
        self.assertIsInstance(store, MekoContextStore)
        transport = FakeTransport({"memory_add": {"id": "m1"}})
        store.transport = transport
        store.sleeper = lambda _d: None
        store.add_memory("trail", author="risk-arbiter")
        self.assertNotIn("Authorization", transport.requests[0]["headers"])
        self.assertIn("User-Agent", transport.requests[0]["headers"])

    def test_cloud_without_key_still_clear_error_and_demo_default(self):
        with self.assertRaises(MekoError):
            MekoContextStore(api_key="", datapack_id="")
        clean = {k: v for k, v in os.environ.items()
                 if not k.startswith("MEKO_")}
        with mock.patch.dict(os.environ, clean, clear=True):
            self.assertIsInstance(store_from_env(), LocalContextStore)


class ResilienceTests(unittest.TestCase):
    def test_retry_429_then_success(self):
        state = {"calls": 0}

        def hook(method, url, headers, body, transport):
            payload = json.loads(body) if body else {}
            if payload.get("method") == "tools/call":
                state["calls"] += 1
                if state["calls"] == 1:
                    return 429, {"Retry-After": "0"}, b"rate limited"
            return None

        delays = []
        store, _ = make_store({"memory_add": {"id": "m1"}}, raw_hook=hook,
                              sleeper=delays.append)
        mem = store.add_memory("trail", author="risk-arbiter")
        self.assertEqual(mem["id"], "m1")
        self.assertEqual(state["calls"], 2)
        self.assertEqual(delays, [0.0])  # Retry-After honoured

    def test_retry_5xx_bounded(self):
        state = {"calls": 0}

        def hook(method, url, headers, body, transport):
            payload = json.loads(body) if body else {}
            if payload.get("method") == "tools/call":
                state["calls"] += 1
                return 503, {}, b"unavailable"
            return None

        store, _ = make_store({"memory_add": {"id": "m1"}}, raw_hook=hook)
        with self.assertRaises(MekoError):
            store.add_memory("trail", author="risk-arbiter")
        self.assertEqual(state["calls"], 3)  # initial + max 2 retries

    def test_no_retry_on_quota_http(self):
        state = {"calls": 0}

        def hook(method, url, headers, body, transport):
            payload = json.loads(body) if body else {}
            if payload.get("method") == "tools/call":
                state["calls"] += 1
                return 429, {}, json.dumps(
                    {"error": {"code": "free_tier_limit_reached"}}).encode()
            return None

        store, _ = make_store({"memory_add": {"id": "m1"}}, raw_hook=hook)
        with self.assertRaises(MekoError) as ctx:
            store.add_memory("trail", author="risk-arbiter")
        self.assertEqual(state["calls"], 1)
        self.assertIn("free_tier_limit_reached", str(ctx.exception))

    def test_no_retry_on_quota_tool_error(self):
        store, transport = make_store({"memory_search": {
            "isError": True,
            "content": [{"type": "text",
                         "text": "free_tier_limit_reached: upgrade"}]}})
        with self.assertRaises(MekoError) as ctx:
            store.search_memories("trail")
        self.assertIn("free_tier_limit_reached", str(ctx.exception))
        self.assertEqual(len(transport.tool_calls("memory_search")), 1)

    def test_session_loss_404_reinitializes_once(self):
        state = {"tool_calls": 0, "initializes": 0}

        def hook(method, url, headers, body, transport):
            payload = json.loads(body) if body else {}
            if payload.get("method") == "initialize":
                state["initializes"] += 1
            if payload.get("method") == "tools/call":
                state["tool_calls"] += 1
                if state["tool_calls"] == 1:
                    return 404, {}, b"session not found"
            return None

        store, _ = make_store({"memory_add": {"id": "m1"}}, raw_hook=hook)
        mem = store.add_memory("trail", author="risk-arbiter")
        self.assertEqual(mem["id"], "m1")
        self.assertEqual(state["initializes"], 2)
        self.assertEqual(state["tool_calls"], 2)

    def test_response_id_mismatch_refused(self):
        def hook(method, url, headers, body, transport):
            payload = json.loads(body) if body else {}
            if payload.get("method") == "tools/call":
                return 200, {}, json.dumps(
                    {"jsonrpc": "2.0", "id": 9999,
                     "result": {"content": [
                         {"type": "text",
                          "text": json.dumps({"id": "m1"})}]}}).encode()
            return None

        store, _ = make_store({"memory_add": {"id": "m1"}}, raw_hook=hook)
        with self.assertRaises(MekoError) as ctx:
            store.add_memory("trail", author="risk-arbiter")
        self.assertIn("does not match", str(ctx.exception))


class KnowledgeUploadTests(unittest.TestCase):
    def _upload_store(self, status_sequence=("processing", "ready"),
                      upload_result=None):
        posted = {}
        statuses = list(status_sequence)

        def hook(method, url, headers, body, transport):
            if url == "https://storage.example/upload-1":
                posted.update(method=method, headers=dict(headers), body=body)
                return 201, {}, b""
            return None

        def status_tool(args, transport):
            status = statuses.pop(0) if statuses else "ready"
            return {"document_id": args["document_id"], "status": status}

        tools = {
            "knowledgebase_upload_document": upload_result or {
                "document_id": "doc-1",
                "upload_url": "https://storage.example/upload-1"},
            "knowledgebase_document_status": status_tool,
        }
        store, transport = make_store(tools, raw_hook=hook)
        return store, transport, posted

    def test_upload_flow_args_bytes_poll_and_no_key_leak(self):
        store, transport, posted = self._upload_store()
        text = "SIM swap then credential reset. " * 200  # > 3072 bytes
        doc = store.add_knowledge("ATO Playbook — SIM swap", text,
                                  tags=["ato", "sim-swap"])
        self.assertEqual(doc["document_id"], "doc-1")
        self.assertEqual(doc["knowledge_status"], "ready")
        upload_args = transport.tool_calls(
            "knowledgebase_upload_document")[0]["arguments"]
        expected = (f"# ATO Playbook — SIM swap\n\n{text}\n"
                    "\nTags: ato, sim-swap\n").encode("utf-8")
        self.assertEqual(upload_args["filename"], "ato-playbook-sim-swap.md")
        self.assertEqual(upload_args["size"], len(expected))
        self.assertEqual(upload_args["content_hash"],
                         hashlib.sha256(expected).hexdigest())
        head = base64.b64decode(upload_args["content_head_base64"])
        self.assertEqual(head, expected[:3072])
        self.assertEqual(posted["method"], "POST")
        # Real Meko requires multipart/form-data with the doc in "file".
        self.assertIn(b'name="file"', posted["body"])
        self.assertIn(expected, posted["body"])
        self.assertTrue(posted["headers"]["Content-Type"].startswith(
            "multipart/form-data; boundary="))
        self.assertNotIn("Authorization", posted["headers"])
        status_calls = transport.tool_calls("knowledgebase_document_status")
        self.assertEqual(len(status_calls), 2)  # processing -> ready
        self.assertEqual(status_calls[0]["arguments"]["document_id"], "doc-1")
        # In-process dedupe: same document is not uploaded twice.
        again = store.add_knowledge("ATO Playbook — SIM swap", text,
                                    tags=["ato", "sim-swap"])
        self.assertEqual(again["document_id"], "doc-1")
        self.assertEqual(len(transport.tool_calls(
            "knowledgebase_upload_document")), 1)

    def test_upload_s3_presigned_fields_before_file(self):
        # Meko Cloud returns an S3 presigned POST: fields (key, policy,
        # signature) must precede the file field or S3 rejects it.
        store, _, posted = self._upload_store(upload_result={
            "url": "https://storage.example/upload-1",
            "fields": {"key": "kb/doc.md", "policy": "p",
                       "X-Amz-Signature": "sig"},
            "key": "kb/doc.md", "already_uploaded": False})
        doc = store.add_knowledge("Playbook", "text")
        body = posted["body"]
        self.assertIn(b'name="key"', body)
        self.assertLess(body.index(b'name="key"'),
                        body.index(b'name="file"'))
        # Presigned signature is never retained in the returned doc.
        self.assertNotIn("sig", json.dumps(doc.get("raw") or {}))

    def test_upload_without_url_or_id_fails_closed(self):
        store, _, _ = self._upload_store(upload_result={"ok": True})
        with self.assertRaises(MekoError) as ctx:
            store.add_knowledge("Playbook", "text")
        self.assertIn("NOT stored as searchable", str(ctx.exception))

    def test_upload_indexing_failure_raises(self):
        store, _, _ = self._upload_store(status_sequence=("failed",))
        with self.assertRaises(MekoError) as ctx:
            store.add_knowledge("Playbook", "text")
        self.assertIn("indexing failed", str(ctx.exception))

    def test_upload_still_indexing_reported_pending_not_ready(self):
        store, _, _ = self._upload_store(
            status_sequence=("processing",) * 10)
        store.knowledge_poll_attempts = 3
        doc = store.add_knowledge("Playbook", "text")
        self.assertEqual(doc["knowledge_status"], "pending")
        self.assertIn("not claimed ready", doc["status_note"])


class LiveCheckAndCanonicalTests(unittest.TestCase):
    def test_live_check_no_key_exits_2_and_writes_no_evidence(self):
        evidence = os.path.join(ROOT, "docs", "meko-live-evidence.json")
        before = None
        if os.path.exists(evidence):
            with open(evidence, "rb") as fh:
                before = fh.read()
        env = {k: v for k, v in os.environ.items()
               if not k.startswith("MEKO_")}
        proc = subprocess.run([sys.executable, "meko_live_check.py"],
                              capture_output=True, text=True, env=env,
                              cwd=ROOT, timeout=30)
        self.assertEqual(proc.returncode, 2)
        self.assertIn("MEKO_API_KEY is not set", proc.stdout)
        self.assertIn("cloud.mekodata.ai", proc.stdout)
        after = None
        if os.path.exists(evidence):
            with open(evidence, "rb") as fh:
                after = fh.read()
        self.assertEqual(before, after)

    def test_canonical_demo_scores_unchanged(self):
        engine = Engine()
        case_a = engine.run("case-a", "shared")
        case_b = engine.run("case-b", "shared")
        baseline = engine.run("case-b", "baseline")
        case_c = engine.run("case-c", "shared")
        case_d = engine.run("case-d", "shared")
        self.assertEqual(case_a["risk_score"], 80.3)
        self.assertEqual(case_b["risk_score"], 81.4)
        self.assertEqual(case_b["fingerprint"]["matched_fields"], 6)
        self.assertEqual(case_b["fingerprint"]["source_case"], "case-a")
        self.assertEqual(baseline["risk_score"], 45.1)
        self.assertEqual(case_c["risk_score"], 13.8)
        self.assertEqual(case_d["risk_score"], 50.9)


if __name__ == "__main__":
    unittest.main()


class LiveVerifiedShapeTests(unittest.TestCase):
    """Shapes verified against local OSS Meko 1.20261215.0 on 2026-12-21."""

    def test_structured_result_json_string_unwrapped(self):
        payload = MekoContextStore._tool_result(
            {"structuredContent": {"result": '{"id": "conv-1"}'}},
            "conversation_create")
        self.assertEqual(payload, {"id": "conv-1"})

    def test_structured_error_object_raises(self):
        with self.assertRaises(MekoError):
            MekoContextStore._tool_result(
                {"structuredContent": {"result":
                    '{"error":"conversation_id_required","detail":"x"}'}},
                "memory_add")

    def test_context_search_results_buckets_and_chunk_text(self):
        hits = MekoContextStore._normalize_hits({"results": {
            "knowledge_base": [{"id": "k1", "chunk_text": "trail text",
                                "document_id": "d1"}],
            "memory": [{"id": "m1", "memory": "finding",
                        "metadata": {"scope": "private"}}]}})
        self.assertEqual(len(hits), 2)
        by_text = {h["text"]: h for h in hits}
        self.assertEqual(by_text["trail text"]["kind"], "knowledge")

    def test_promoted_trail_effective_scope_shared(self):
        hits = MekoContextStore._normalize_hits({"results": [
            {"id": "m1", "memory": "trail",
             "metadata": {"scope": "private",
                          "type": "attacker-fingerprint"}}]})
        self.assertEqual(hits[0]["scope"], "shared")

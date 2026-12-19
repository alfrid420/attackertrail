"""Context layer for AttackerTrail.

Two implementations of one interface:

* ``LocalContextStore`` — zero-dependency in-memory store used in demo mode.
  It faithfully mirrors Meko's context model (private memory -> promoted
  shared memory, knowledge documents, conversations, artifacts, decision
  traces, learning weights) so the whole demo runs with no account or key.
* ``MekoContextStore`` — the real client. Memory / knowledge / conversation /
  artifact operations go over MCP JSON-RPC (streamable HTTP) to
  https://mcp.mekodata.ai/mcp . REST (https://api.mekodata.ai/api/v1) is
  used in the run path only to ensure a datapack exists on startup when
  ``MEKO_DATAPACK_ID`` is unset (list, reuse an ``attackertrail`` datapack,
  or create one); the REST artifact/promote helpers are utility/fallback
  functions, not used by the engine (MCP is). Auth is
  ``Authorization: Bearer $MEKO_API_KEY`` plus a mandatory ``User-Agent``.

The Meko transport is injectable so tests can verify exact request payloads
and headers with a mock transport and no network.
"""
from __future__ import annotations

import base64
import hashlib
import json
import math
import os
import re
import time
import urllib.error
import urllib.request
import uuid
from collections import Counter

MEKO_MCP_URL = "https://mcp.mekodata.ai/mcp"
MEKO_REST_BASE = "https://api.mekodata.ai/api/v1"
USER_AGENT = "attackertrail/1.0 (ContextCon hackathon)"

_TOKEN_RE = re.compile(r"[a-z0-9][a-z0-9\-_]*")
_STOP = {
    "the", "a", "an", "and", "or", "of", "to", "in", "on", "for", "with",
    "is", "was", "were", "at", "by", "from", "this", "that", "it", "as",
}


def tokenize(text: str) -> list[str]:
    return [t for t in _TOKEN_RE.findall((text or "").lower()) if t not in _STOP]


def _now() -> float:
    return time.time()


def _short_id(prefix: str) -> str:
    return f"{prefix}-{uuid.uuid4().hex[:8]}"


class ContextStore:
    """Interface every context backend implements."""

    mode = "abstract"

    def add_memory(self, text, author, scope="private", tags=None, metadata=None):
        raise NotImplementedError

    def search_memories(self, query, limit=5, scope=None, reader=None):
        raise NotImplementedError

    def context_search(self, query, limit=8, reader=None):
        """Unified search across memory + knowledge (Meko: context_search).

        Returns normalized hits, each tagged ``kind`` = "memory" or
        "knowledge". The Historian's recall goes through this first and
        falls back to ``search_memories`` on failure / no trail found.
        """
        hits = [dict(h, kind="memory") for h in
                self.search_memories(query, limit=limit, scope="shared",
                                     reader=reader)]
        hits += [dict(h, kind="knowledge") for h in
                 self.search_knowledge(query, limit=limit, reader=reader)]
        hits.sort(key=lambda h: h.get("relevance") or 0, reverse=True)
        return hits[:limit]

    def promote_memory(self, memory_id, actor="risk-arbiter"):
        raise NotImplementedError

    def add_knowledge(self, title, text, tags=None):
        raise NotImplementedError

    def search_knowledge(self, query, limit=3, reader=None):
        raise NotImplementedError

    def create_conversation(self, title, agent_id="attackertrail"):
        raise NotImplementedError

    def add_conversation_message(self, conversation_id, input_text, output_text,
                                 agent_id="attackertrail", reasoning=None):
        raise NotImplementedError

    def put_artifact(self, filename, content, content_type="text/markdown"):
        raise NotImplementedError

    def add_trace(self, case_id, event):
        raise NotImplementedError

    def record_feedback(self, case_id, decision, signal_keys, note=""):
        raise NotImplementedError

    def learning_weights(self):
        return {}

    def status(self):
        return {"mode": self.mode}


# --------------------------------------------------------------------------- #
# Local (demo) store
# --------------------------------------------------------------------------- #
class LocalContextStore(ContextStore):
    """In-memory mirror of a Meko datapack, with TF keyword relevance."""

    mode = "demo"

    def __init__(self, datapack_name="attackertrail-demo (synthetic)"):
        self.datapack_name = datapack_name
        self.memories: dict[str, dict] = {}
        self.knowledge: dict[str, dict] = {}
        self.conversations: dict[str, dict] = {}
        self.artifacts: dict[str, dict] = {}
        self.traces: dict[str, list[dict]] = {}
        self.feedback: list[dict] = []
        self._weights: dict[str, float] = {}
        self.read_log: list[dict] = []

    # -- relevance ------------------------------------------------------- #
    def _score(self, query_tokens, doc_text, doc_tags):
        """TF-style relevance in [0, 1]; exact tag/token hits weigh most."""
        if not query_tokens:
            return 0.0
        counts = Counter(tokenize(doc_text))
        tag_set = {t.lower() for t in (doc_tags or [])}
        raw = 0.0
        matched = 0
        for tok in set(query_tokens):
            if tok in counts:
                matched += 1
                raw += 1.0 + math.log1p(counts[tok])
            if tok in tag_set:
                matched += 1
                raw += 2.5
        if matched == 0:
            return 0.0
        coverage = matched / max(len(set(query_tokens)), 1)
        return round(min(1.0, 0.35 * coverage + 0.65 * (raw / (raw + 6.0))), 4)

    # -- memory ---------------------------------------------------------- #
    def add_memory(self, text, author, scope="private", tags=None, metadata=None):
        mem = {
            "id": _short_id("mem"),
            "text": text,
            "author": author,
            "scope": scope,  # private -> shared via promote_memory
            "tags": list(tags or []),
            "metadata": dict(metadata or {}),
            "created_at": _now(),
            "promoted_by": None,
            "read_by": [],
        }
        self.memories[mem["id"]] = mem
        return dict(mem)

    def search_memories(self, query, limit=5, scope=None, reader=None):
        qt = tokenize(query)
        hits = []
        for mem in self.memories.values():
            if scope and mem["scope"] != scope:
                continue
            score = self._score(qt, mem["text"], mem["tags"])
            if score > 0:
                hit = dict(mem)
                hit["relevance"] = score
                hits.append(hit)
        hits.sort(key=lambda h: h["relevance"], reverse=True)
        hits = hits[:limit]
        if reader:
            for hit in hits:
                self.read_log.append(
                    {"reader": reader, "memory_id": hit["id"],
                     "relevance": hit["relevance"], "at": _now()})
                stored = self.memories[hit["id"]]
                if reader not in stored["read_by"]:
                    stored["read_by"].append(reader)
        return hits

    def context_search(self, query, limit=8, reader=None):
        # Local equivalent of Meko context_search: one unified call over
        # shared memory + knowledge, relevance-merged.
        return ContextStore.context_search(self, query, limit=limit,
                                           reader=reader)

    def promote_memory(self, memory_id, actor="risk-arbiter"):
        mem = self.memories.get(memory_id)
        if mem is None:
            raise KeyError(f"unknown memory id: {memory_id}")
        mem["scope"] = "shared"
        mem["promoted_by"] = actor
        return dict(mem)

    # -- knowledge ------------------------------------------------------- #
    def add_knowledge(self, title, text, tags=None):
        doc = {"id": _short_id("kb"), "title": title, "text": text,
               "tags": list(tags or []), "created_at": _now()}
        self.knowledge[doc["id"]] = doc
        return dict(doc)

    def search_knowledge(self, query, limit=3, reader=None):
        qt = tokenize(query)
        hits = []
        for doc in self.knowledge.values():
            score = self._score(qt, doc["title"] + " " + doc["text"], doc["tags"])
            if score > 0:
                hit = dict(doc)
                hit["relevance"] = score
                hits.append(hit)
        hits.sort(key=lambda h: h["relevance"], reverse=True)
        return hits[:limit]

    # -- conversations --------------------------------------------------- #
    def create_conversation(self, title, agent_id="attackertrail"):
        conv = {"id": _short_id("conv"), "title": title, "agent_id": agent_id,
                "messages": [], "created_at": _now()}
        self.conversations[conv["id"]] = conv
        return dict(conv)

    def add_conversation_message(self, conversation_id, input_text, output_text,
                                 agent_id="attackertrail", reasoning=None):
        conv = self.conversations.get(conversation_id)
        if conv is None:
            raise KeyError(f"unknown conversation id: {conversation_id}")
        msg = {"input": input_text, "output": output_text, "agent_id": agent_id,
               "reasoning": reasoning, "at": _now()}
        conv["messages"].append(msg)
        return dict(msg)

    # -- artifacts / traces / learning ----------------------------------- #
    def put_artifact(self, filename, content, content_type="text/markdown"):
        if isinstance(content, str):
            content = content.encode("utf-8")
        digest = hashlib.sha256(content).hexdigest()
        art = {"id": _short_id("art"), "filename": filename,
               "content_type": content_type, "sha256": digest,
               "size_bytes": len(content), "created_at": _now()}
        self.artifacts[art["id"]] = {**art, "_content": content}
        return art

    def add_trace(self, case_id, event):
        entry = {**event, "at": _now()}
        self.traces.setdefault(case_id, []).append(entry)
        return entry

    def record_feedback(self, case_id, decision, signal_keys, note=""):
        """Learning: analyst verdicts reweight the signals that fired.

        Block/Escalate confirm the signals (weight up, capped); Allow on a
        flagged case teaches the system those signals were benign here
        (weight down, floored). Weights multiply future agent scoring.
        """
        delta = {"block": 0.06, "escalate": 0.03, "allow": -0.08}.get(decision, 0.0)
        changed = {}
        for key in signal_keys or []:
            old = self._weights.get(key, 1.0)
            new = round(min(1.30, max(0.70, old + delta)), 4)
            self._weights[key] = new
            changed[key] = {"from": old, "to": new}
        record = {"case_id": case_id, "decision": decision, "note": note,
                  "weights_changed": changed, "at": _now()}
        self.feedback.append(record)
        return record

    def learning_weights(self):
        return dict(self._weights)

    def status(self):
        return {
            "mode": self.mode,
            "datapack": self.datapack_name,
            "memories": len(self.memories),
            "shared_memories": sum(1 for m in self.memories.values()
                                   if m["scope"] == "shared"),
            "knowledge_docs": len(self.knowledge),
            "conversations": len(self.conversations),
            "artifacts": len(self.artifacts),
            "learning_weights": self.learning_weights(),
        }


# --------------------------------------------------------------------------- #
# Real Meko store (MCP JSON-RPC + REST)
# --------------------------------------------------------------------------- #
class MekoError(RuntimeError):
    """Clear, user-facing Meko failure (never a raw stack trace in the UI)."""


def _urllib_transport(method, url, headers, body):
    req = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            return resp.status, dict(resp.headers.items()), resp.read()
    except urllib.error.HTTPError as exc:
        return exc.code, dict(exc.headers.items()) if exc.headers else {}, exc.read()
    except urllib.error.URLError as exc:
        raise MekoError(f"Could not reach Meko at {url}: {exc.reason}") from exc


class MekoContextStore(ContextStore):
    """Real Meko datapack client.

    MCP (streamable HTTP, JSON-RPC 2.0): initialize -> notifications/initialized
    -> tools/call. Handles both plain-JSON and SSE (``data:`` line) responses
    and echoes the ``Mcp-Session-Id`` header when the server issues one.
    REST is used on startup to ensure a datapack (list/create) when no
    datapack id is configured; REST artifact/promote helpers below are
    utility/fallback only — the engine's run path is MCP.
    """

    mode = "meko"

    def __init__(self, api_key=None, datapack_id=None, transport=None,
                 mcp_url=MEKO_MCP_URL, rest_base=MEKO_REST_BASE):
        self.api_key = api_key if api_key is not None else os.environ.get("MEKO_API_KEY", "")
        self.datapack_id = (datapack_id if datapack_id is not None
                            else os.environ.get("MEKO_DATAPACK_ID", ""))
        if not self.api_key:
            raise MekoError(
                "MEKO_API_KEY is not set. Sign up free at cloud.mekodata.ai, "
                "create a key under Settings > API Keys, then export "
                "MEKO_API_KEY and MEKO_DATAPACK_ID. Demo mode needs neither.")
        self.transport = transport or _urllib_transport
        self.mcp_url = mcp_url
        self.rest_base = rest_base.rstrip("/")
        self._session_id = None
        self._initialized = False
        self._rpc_id = 0
        self._weights: dict[str, float] = {}
        self._local_traces: dict[str, list[dict]] = {}

    # -- plumbing -------------------------------------------------------- #
    def _headers(self, extra=None):
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["Mcp-Session-Id"] = self._session_id
        if extra:
            headers.update(extra)
        return headers

    @staticmethod
    def _parse_body(raw: bytes):
        text = raw.decode("utf-8", "replace").strip()
        if not text:
            return None
        if text.startswith("event:") or "\ndata:" in text or text.startswith("data:"):
            payloads = [ln[5:].strip() for ln in text.splitlines()
                        if ln.startswith("data:")]
            for payload in reversed(payloads):
                try:
                    return json.loads(payload)
                except json.JSONDecodeError:
                    continue
            raise MekoError("Meko returned an unparseable SSE response.")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            raise MekoError(f"Meko returned non-JSON response: {text[:200]}") from exc

    def _rpc(self, method, params=None, notification=False):
        self._rpc_id += 1
        payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notification:
            payload["id"] = self._rpc_id
        status, headers, raw = self.transport(
            "POST", self.mcp_url, self._headers(),
            json.dumps(payload).encode("utf-8"))
        for key, value in (headers or {}).items():
            if key.lower() == "mcp-session-id" and value:
                self._session_id = value
        if status >= 400:
            raise MekoError(f"Meko MCP {method} failed (HTTP {status}): "
                            f"{raw.decode('utf-8', 'replace')[:300]}")
        if notification:
            return None
        data = self._parse_body(raw)
        if isinstance(data, dict) and data.get("error"):
            err = data["error"]
            raise MekoError(f"Meko MCP {method} error: {err.get('message', err)}")
        return (data or {}).get("result")

    def _ensure_initialized(self):
        if self._initialized:
            return
        self._rpc("initialize", {
            "protocolVersion": "2025-03-26",
            "capabilities": {},
            "clientInfo": {"name": "attackertrail", "version": "1.0"},
        })
        self._rpc("notifications/initialized", {}, notification=True)
        self._initialized = True

    def call_tool(self, name, arguments):
        self._ensure_initialized()
        args = dict(arguments)
        if self.datapack_id and "datapack_id" not in args:
            args["datapack_id"] = self.datapack_id
        result = self._rpc("tools/call", {"name": name, "arguments": args})
        return self._tool_result(result, name)

    @staticmethod
    def _tool_result(result, name):
        if result is None:
            return {}
        if isinstance(result, dict) and result.get("isError"):
            raise MekoError(f"Meko tool {name} returned an error: {result}")
        content = result.get("content") if isinstance(result, dict) else None
        if isinstance(content, list):
            texts = [c.get("text", "") for c in content
                     if isinstance(c, dict) and c.get("type") == "text"]
            joined = "\n".join(t for t in texts if t)
            if joined:
                try:
                    return json.loads(joined)
                except json.JSONDecodeError:
                    return {"text": joined}
        return result

    def _rest(self, method, path, body=None):
        status, _headers, raw = self.transport(
            method, self.rest_base + path, self._headers(),
            json.dumps(body).encode("utf-8") if body is not None else None)
        data = self._parse_body(raw) if raw else {}
        if status >= 400:
            message = ""
            if isinstance(data, dict):
                message = (data.get("error") or {}).get("message", "")
            raise MekoError(f"Meko REST {method} {path} failed "
                            f"(HTTP {status}) {message}".strip())
        return data.get("data", data) if isinstance(data, dict) else data

    # -- datapack management (REST) -------------------------------------- #
    def list_datapacks(self, limit=100):
        return self._rest("GET", f"/datapacks?limit={limit}")

    def create_datapack(self, name, description="AttackerTrail fraud memory"):
        data = self._rest("POST", "/datapacks",
                          {"name": name, "description": description})
        if isinstance(data, dict) and data.get("datapack_id"):
            self.datapack_id = data["datapack_id"]
        return data

    def ensure_datapack(self, name="attackertrail"):
        """Startup datapack ensure (REST list/create), key-present only.

        No-op (and no network call) when MEKO_DATAPACK_ID is already set.
        Otherwise reuses an existing datapack whose name starts with
        ``attackertrail`` or creates one, so a key alone is enough to run.
        """
        if self.datapack_id:
            return {"datapack_id": self.datapack_id, "created": False,
                    "reused": False, "source": "MEKO_DATAPACK_ID"}
        packs = self.list_datapacks()
        if isinstance(packs, dict):
            packs = packs.get("datapacks") or packs.get("items") or []
        for pack in packs or []:
            if isinstance(pack, dict) and str(
                    pack.get("name", "")).lower().startswith(name):
                self.datapack_id = pack.get("datapack_id") or pack.get("id", "")
                return {"datapack_id": self.datapack_id, "created": False,
                        "reused": True, "source": "existing datapack"}
        created = self.create_datapack(name)
        return {"datapack_id": self.datapack_id, "created": True,
                "reused": False, "source": "created on startup",
                "raw": created}

    # -- memory ---------------------------------------------------------- #
    def add_memory(self, text, author, scope="private", tags=None, metadata=None):
        result = self.call_tool("memory_add", {
            "text": text,
            "agent_id": author,
            "metadata": {**(metadata or {}), "scope": scope, "tags": tags or [],
                         "author": author, "source": "attackertrail"},
        })
        mem_id = ""
        if isinstance(result, dict):
            mem_id = (result.get("id") or result.get("memory_id") or
                      (result.get("memory") or {}).get("id", ""))
        return {"id": mem_id or _short_id("meko-mem"), "text": text,
                "author": author, "scope": scope, "tags": list(tags or []),
                "metadata": dict(metadata or {}), "raw": result}

    @staticmethod
    def _normalize_hits(result):
        """Normalize MCP search results to hits tagged by ``kind``.

        ``context_search`` returns separate memory / knowledge_base /
        conversation buckets; promoted memories may surface in the
        knowledge bucket, so bucket origin is preserved as ``kind`` but
        never used to discard a hit. ``scope`` is None when metadata did
        not round-trip (unknown), distinct from a known private scope.
        """
        tagged = []  # (item, kind)
        if isinstance(result, dict):
            for key in ("memories", "results", "items", "data", "hits"):
                if isinstance(result.get(key), list):
                    tagged = [(item, "memory") for item in result[key]]
                    break
            else:
                for bucket, kind in (("memory", "memory"),
                                     ("knowledge_base", "knowledge"),
                                     ("conversation", "conversation")):
                    val = result.get(bucket)
                    if isinstance(val, list):
                        tagged.extend((item, kind) for item in val)
                    elif isinstance(val, dict) and isinstance(
                            val.get("results"), list):
                        tagged.extend((item, kind) for item in val["results"])
        elif isinstance(result, list):
            tagged = [(item, "memory") for item in result]
        hits = []
        for item, kind in tagged:
            if not isinstance(item, dict):
                continue
            meta = item.get("metadata") or {}
            hits.append({
                "id": item.get("id") or item.get("memory_id") or "",
                "text": item.get("text") or item.get("content")
                        or item.get("memory", ""),
                "author": meta.get("author", "meko"),
                "scope": meta.get("scope"),  # None = metadata lost
                "tags": meta.get("tags", []),
                "metadata": meta,
                "relevance": item.get("score", item.get("relevance", 0.0)),
                "kind": kind,
            })
        return hits

    def search_memories(self, query, limit=5, scope=None, reader=None):
        result = self.call_tool("memory_search", {
            "query": query, "limit": limit,
            "agent_id": reader or "attackertrail",
        })
        hits = self._normalize_hits(result)
        if scope:
            scoped = [h for h in hits if h["scope"] == scope]
            if scoped:
                hits = scoped
            elif any(h["scope"] is not None for h in hits):
                # Scope metadata round-tripped and nothing matched: those
                # are other-scope (e.g. private) memories. Never leak them
                # through an unfiltered fallback.
                hits = []
            # else: scope metadata was lost in the round-trip (promoted
            # memories move layers on Meko) — keep hits; the engine parses
            # fingerprint/status from the memory text, not metadata.
        return hits[:limit]

    def context_search(self, query, limit=8, reader=None, agent_id=None):
        """Unified Meko context_search: memory + knowledge + conversations.

        This is the Historian's primary recall path in Meko mode, because
        promoted fingerprints live in the shared knowledge layer and may
        not come back from memory_search alone.
        """
        result = self.call_tool("context_search", {
            "query": query, "limit": limit,
            "agent_id": agent_id or reader or "attackertrail"})
        return self._normalize_hits(result)[:limit]

    def promote_memory(self, memory_id, actor="risk-arbiter"):
        result = self.call_tool("memory_promote", {
            "memory_ids": [memory_id], "agent_id": actor})
        return {"id": memory_id, "scope": "shared", "promoted_by": actor,
                "raw": result}

    def promote_memories_rest(self, memory_ids):
        """Utility/fallback only — engine promotes via MCP memory_promote."""
        return self._rest("POST", "/promote-memories", {
            "datapack_id": self.datapack_id, "memory_ids": list(memory_ids)})

    # -- knowledge ------------------------------------------------------- #
    def add_knowledge(self, title, text, tags=None):
        # Playbook docs are stored as a versioned artifact in the datapack;
        # retrieval for reasoning uses knowledgebase_search (docs uploaded
        # via the portal / upload-url flow are searched the same way).
        art = self.put_artifact(
            re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + ".md",
            f"# {title}\n\n{text}\n")
        return {"id": art.get("id", ""), "title": title, "text": text,
                "tags": list(tags or [])}

    def search_knowledge(self, query, limit=3, reader=None):
        result = self.call_tool("knowledgebase_search", {
            "query": query, "limit": limit,
            "agent_id": reader or "attackertrail"})
        hits = self._normalize_hits(result)
        for hit in hits:
            hit.setdefault("title", (hit["text"] or "Knowledge")[:80])
        return hits[:limit]

    # -- conversations --------------------------------------------------- #
    def create_conversation(self, title, agent_id="attackertrail"):
        result = self.call_tool("conversation_create", {
            "agent_id": agent_id, "title": title,
            "session_id": _short_id("attackertrail")})
        conv_id = ""
        if isinstance(result, dict):
            conv_id = (result.get("id") or result.get("conversation_id") or
                       (result.get("conversation") or {}).get("id", ""))
        return {"id": conv_id, "title": title, "agent_id": agent_id, "raw": result}

    def add_conversation_message(self, conversation_id, input_text, output_text,
                                 agent_id="attackertrail", reasoning=None):
        return self.call_tool("conversation_add_message", {
            "conversation_id": conversation_id, "input": input_text,
            "output": output_text, "agent_id": agent_id,
            "reasoning": reasoning or ""})

    # -- artifacts / traces / learning ----------------------------------- #
    def put_artifact(self, filename, content, content_type="text/markdown"):
        if isinstance(content, str):
            content = content.encode("utf-8")
        result = self.call_tool("artifact_put", {
            "filename": filename, "content_type": content_type,
            "content_base64": base64.b64encode(content).decode("ascii")})
        digest = hashlib.sha256(content).hexdigest()
        art_id = ""
        if isinstance(result, dict):
            art_id = result.get("id") or result.get("content_hash") or ""
        return {"id": art_id or digest[:16], "filename": filename,
                "content_type": content_type, "sha256": digest,
                "size_bytes": len(content), "raw": result}

    def put_artifact_rest(self, filename, content, content_type="text/markdown"):
        """Utility/fallback only — engine stores artifacts via MCP."""
        if isinstance(content, str):
            content = content.encode("utf-8")
        return self._rest("POST", f"/datapacks/{self.datapack_id}/artifacts", {
            "filename": filename, "content_type": content_type,
            "content_base64": base64.b64encode(content).decode("ascii")})

    def add_trace(self, case_id, event):
        # Decision traces are persisted as conversation reasoning turns by the
        # engine; keep a local copy for the UI replay as well.
        entry = {**event, "at": _now()}
        self._local_traces.setdefault(case_id, []).append(entry)
        return entry

    def record_feedback(self, case_id, decision, signal_keys, note=""):
        delta = {"block": 0.06, "escalate": 0.03, "allow": -0.08}.get(decision, 0.0)
        changed = {}
        for key in signal_keys or []:
            old = self._weights.get(key, 1.0)
            new = round(min(1.30, max(0.70, old + delta)), 4)
            self._weights[key] = new
            changed[key] = {"from": old, "to": new}
        self.add_memory(
            f"Analyst verdict on case {case_id}: {decision}. {note} "
            f"Learning weight changes: {json.dumps(changed)}",
            author="human-analyst", scope="shared",
            tags=["learning", "verdict", decision],
            metadata={"type": "learning-feedback", "case_id": case_id})
        return {"case_id": case_id, "decision": decision, "note": note,
                "weights_changed": changed, "at": _now()}

    def learning_weights(self):
        return dict(self._weights)

    def status(self):
        return {"mode": self.mode, "datapack": self.datapack_id or "(not set)",
                "mcp_url": self.mcp_url, "rest_base": self.rest_base,
                "learning_weights": self.learning_weights()}


def store_from_env():
    """Meko mode iff MEKO_API_KEY is present; otherwise demo mode."""
    if os.environ.get("MEKO_API_KEY"):
        return MekoContextStore()
    return LocalContextStore()

"""Context layer for AttackerTrail.

Two implementations of one interface:

* ``LocalContextStore`` — zero-dependency in-memory store used in demo mode.
  It faithfully mirrors Meko's context model (private memory -> promoted
  shared memory, knowledge documents, conversations, artifacts, decision
  traces, learning weights) so the whole demo runs with no account or key.
* ``MekoContextStore`` — the real client. Memory / knowledge / conversation /
  artifact operations go over MCP JSON-RPC (streamable HTTP) to
  https://mcp.mekodata.ai/mcp (knowledge documents via the knowledgebase
  presigned-upload flow, so playbooks are indexed and searchable — artifacts
  are not searched). REST (https://api.mekodata.ai/api/v1) is used in the
  run path only to ensure a datapack exists on startup when
  ``MEKO_DATAPACK_ID`` is unset (list, reuse an ``attackertrail`` datapack,
  or create one); the REST artifact/promote helpers are utility/fallback
  functions, not used by the engine (MCP is). Auth is
  ``Authorization: Bearer $MEKO_API_KEY`` plus a mandatory ``User-Agent``.
  ``MEKO_MCP_URL`` / ``MEKO_REST_BASE`` override the endpoints for a local
  open-source Meko (e.g. http://127.0.0.1:7777/mcp, SQLite-backed — not
  YugabyteDB; see docs/MEKO-DATAPACK.md).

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

from .governance import GovernanceError, require as _gov_require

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

    def add_memory(self, text, author, scope="private", tags=None, metadata=None, conversation_id=None):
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

    def record_feedback(self, case_id, decision, signal_keys, note="", conversation_id=None, actor="human-analyst"):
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
    def add_memory(self, text, author, scope="private", tags=None, metadata=None, conversation_id=None):
        _gov_require(author, "write_shared" if scope == "shared" else "write_private")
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
        _gov_require(actor, "promote")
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

    def record_feedback(self, case_id, decision, signal_keys, note="", conversation_id=None, actor="human-analyst"):
        """Learning: analyst verdicts reweight the signals that fired.

        Block/Escalate confirm the signals (weight up, capped); Allow on a
        flagged case teaches the system those signals were benign here
        (weight down, floored). Weights multiply future agent scoring.
        """
        _gov_require(actor, "feedback")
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


# Wide-fetch width for Meko searches: fetch more than the caller asked for,
# scope-filter / dedupe locally, then cut to the requested limit. Promoted
# trails compete with private findings and playbook chunks in one ranking,
# so a narrow fetch can crowd the trail out before filtering even runs.
WIDE_FETCH_LIMIT = 20

# Knowledge-base upload: the presigned-upload contract sends a head sample
# of the document (first 3072 bytes, base64) with the upload request.
KNOWLEDGE_HEAD_BYTES = 3072

_KB_READY = {"ready", "indexed", "complete", "completed", "available",
             "success", "succeeded", "done", "searchable"}
_KB_FAILED = {"failed", "error", "rejected", "invalid"}


def _extract_id(result, id_keys):
    """Find an id in the many shapes MCP tool results arrive in.

    Checks direct keys, then nested containers (``data`` / ``memory`` /
    ``conversation`` / ``document`` / ``artifact`` / ``result``), then list
    variants (``memories[0].id``, ``ids[0]`` as a bare string, ...).
    Returns "" when no id is present anywhere — callers fail closed.
    """
    if isinstance(result, str):
        return result
    if isinstance(result, list):
        for item in result:
            found = _extract_id(item, id_keys)
            if found:
                return found
        return ""
    if not isinstance(result, dict):
        return ""
    for key in id_keys:
        value = result.get(key)
        if isinstance(value, (str, int)) and str(value):
            return str(value)
    for container in ("data", "memory", "conversation", "document",
                      "artifact", "result", "item", "upload"):
        nested = result.get(container)
        if isinstance(nested, (dict, list)):
            found = _extract_id(nested, id_keys)
            if found:
                return found
    for list_key in ("memories", "results", "items", "documents", "ids",
                     "memory_ids", "document_ids"):
        nested = result.get(list_key)
        if isinstance(nested, list):
            found = _extract_id(nested, id_keys)
            if found:
                return found
    # Plain-text confirmation, e.g. "Memory added with id: abc-123".
    # Conservative: only an explicitly labelled id is parsed, never a
    # bare token guessed out of prose.
    text = result.get("text")
    if isinstance(text, str):
        labels = "|".join(re.escape(k) for k in id_keys)
        match = re.search(rf"(?:{labels})[\"']?\s*[:=]\s*[\"']?"
                          r"([A-Za-z0-9][A-Za-z0-9\-_]{2,})", text)
        if match:
            return match.group(1)
    return ""


def _extract_field(result, keys):
    """Like _extract_id but for arbitrary string fields (urls, status)."""
    if isinstance(result, dict):
        for key in keys:
            value = result.get(key)
            if isinstance(value, str) and value:
                return value
        for container in ("data", "document", "upload", "result", "item"):
            nested = result.get(container)
            if isinstance(nested, dict):
                found = _extract_field(nested, keys)
                if found:
                    return found
    return ""


def _dedupe_hits(hits):
    """Drop duplicate hits (same id across buckets, or identical text)."""
    seen, out = set(), []
    for hit in hits:
        if hit.get("id"):
            key = ("id", hit["id"])
        else:
            key = ("text", hit.get("kind"),
                   hashlib.sha256((hit.get("text") or "").encode()).hexdigest())
        if key in seen:
            continue
        seen.add(key)
        out.append(hit)
    return out


class MekoContextStore(ContextStore):
    """Real Meko datapack client.

    MCP (streamable HTTP, JSON-RPC 2.0): initialize -> notifications/initialized
    -> tools/call. Handles plain-JSON and SSE (``data:`` line) responses,
    prefers ``structuredContent`` over text content, echoes the
    ``Mcp-Session-Id`` header, retries 429/5xx with backoff (never quota
    errors), and re-initializes once on session loss (HTTP 404).
    REST is used on startup to ensure a datapack (list/create) when no
    datapack id is configured; REST artifact/promote helpers are
    utility/fallback only — the engine's run path is MCP.

    Knowledge documents go through the knowledgebase presigned-upload flow
    (``knowledgebase_upload_document`` -> POST bytes -> poll
    ``knowledgebase_document_status``) so they are actually indexed and
    searchable; artifacts are versioned files and are NOT searched, so
    playbooks must never be stored as artifacts alone.

    Deployment: Meko Cloud by default (YugabyteDB-backed). Setting
    ``MEKO_MCP_URL`` / ``MEKO_REST_BASE`` points at a local open-source
    Meko (e.g. http://127.0.0.1:7777/mcp); that local build is
    SQLite-backed, not YugabyteDB, and is labelled as such in status().
    A localhost endpoint may run without an API key; cloud requires one.
    """

    mode = "meko"

    def __init__(self, api_key=None, datapack_id=None, transport=None,
                 mcp_url=None, rest_base=None, sleeper=None,
                 knowledge_poll_attempts=None, knowledge_poll_interval=1.5,
                 retry_max=2, retry_base_delay=0.5):
        self.api_key = api_key if api_key is not None else os.environ.get("MEKO_API_KEY", "")
        self.datapack_id = (datapack_id if datapack_id is not None
                            else os.environ.get("MEKO_DATAPACK_ID", ""))
        self.mcp_url = mcp_url or os.environ.get("MEKO_MCP_URL") or MEKO_MCP_URL
        self.rest_base = (rest_base or os.environ.get("MEKO_REST_BASE")
                          or MEKO_REST_BASE).rstrip("/")
        if not self.api_key and not self.is_local:
            raise MekoError(
                "MEKO_API_KEY is not set. Sign up free at cloud.mekodata.ai, "
                "create a key under Settings > API Keys, then export "
                "MEKO_API_KEY and MEKO_DATAPACK_ID. Demo mode needs neither. "
                "(A local open-source Meko via MEKO_MCP_URL="
                "http://127.0.0.1:7777/mcp may run without a key.)")
        if knowledge_poll_attempts is None:
            raw_attempts = os.environ.get("MEKO_KNOWLEDGE_POLL_ATTEMPTS", "")
            try:
                knowledge_poll_attempts = int(raw_attempts) if raw_attempts else 6
            except ValueError as exc:
                raise MekoError(
                    "MEKO_KNOWLEDGE_POLL_ATTEMPTS must be an integer, got "
                    f"{raw_attempts!r}.") from exc
        self.transport = transport or _urllib_transport
        self.sleeper = sleeper or time.sleep
        self.knowledge_poll_attempts = max(1, int(knowledge_poll_attempts))
        self.knowledge_poll_interval = knowledge_poll_interval
        self.retry_max = max(0, int(retry_max))
        self.retry_base_delay = retry_base_delay
        self._session_id = None
        self._initialized = False
        self._rpc_id = 0
        self._weights: dict[str, float] = {}
        self._local_traces: dict[str, list[dict]] = {}
        self._conversation_id = None
        self._knowledge_cache: dict[str, dict] = {}

    @property
    def is_local(self):
        host = re.sub(r"^https?://", "", self.mcp_url).split("/")[0]
        host = host.rsplit("@", 1)[-1].split(":")[0].strip("[]").lower()
        return host in ("localhost", "127.0.0.1", "::1")

    @property
    def deployment(self):
        if self.is_local:
            return "local-oss (SQLite-backed, not YugabyteDB)"
        return "meko-cloud (YugabyteDB-backed)"

    # -- plumbing -------------------------------------------------------- #
    def _headers(self, extra=None):
        headers = {
            "User-Agent": USER_AGENT,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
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

    def _request_with_retry(self, method, url, headers, body):
        """One HTTP request with bounded 429/5xx backoff (max retry_max).

        Quota errors (``free_tier_limit_reached``) are never retried —
        retrying cannot restore a lifetime allowance and only burns calls.
        """
        attempt = 0
        while True:
            status, resp_headers, raw = self.transport(method, url, headers, body)
            raw = raw or b""
            if b"free_tier_limit_reached" in raw:
                return status, resp_headers, raw
            if (status == 429 or status >= 500) and attempt < self.retry_max:
                delay = self.retry_base_delay * (2 ** attempt)
                for key, value in (resp_headers or {}).items():
                    if key.lower() == "retry-after":
                        try:
                            delay = min(float(value), 10.0)
                        except (TypeError, ValueError):
                            pass
                self.sleeper(delay)
                attempt += 1
                continue
            return status, resp_headers, raw

    def _rpc(self, method, params=None, notification=False, _reinitialized=False):
        self._rpc_id += 1
        rpc_id = self._rpc_id
        payload = {"jsonrpc": "2.0", "method": method, "params": params or {}}
        if not notification:
            payload["id"] = rpc_id
        status, headers, raw = self._request_with_retry(
            "POST", self.mcp_url, self._headers(),
            json.dumps(payload).encode("utf-8"))
        for key, value in (headers or {}).items():
            if key.lower() == "mcp-session-id" and value:
                self._session_id = value
        if status == 404 and not notification and method != "initialize" \
                and not _reinitialized \
                and (self._session_id or self._initialized):
            # Session loss (server restarted / session expired): drop the
            # stale session, re-initialize once, replay the call once.
            self._session_id = None
            self._initialized = False
            self._ensure_initialized()
            return self._rpc(method, params, notification=notification,
                             _reinitialized=True)
        if status >= 400:
            raise MekoError(f"Meko MCP {method} failed (HTTP {status}): "
                            f"{raw.decode('utf-8', 'replace')[:300]}")
        if notification:
            return None
        data = self._parse_body(raw)
        if isinstance(data, dict):
            if "id" in data and data["id"] != rpc_id:
                raise MekoError(
                    f"Meko MCP {method} response id {data['id']!r} does not "
                    f"match request id {rpc_id!r}; refusing to trust it.")
            if data.get("error"):
                err = data["error"]
                message = err.get("message", err) if isinstance(err, dict) else err
                raise MekoError(f"Meko MCP {method} error: {message}")
        return (data or {}).get("result") if isinstance(data, dict) else data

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
        # Real Meko (verified local OSS 1.20261215.0) requires the stored
        # conversation_id on memory/knowledge tools
        # (conversation_id_required); inject the current case conversation.
        conv = getattr(self, "_conversation_id", None)
        if conv and name != "conversation_create" and "conversation_id" not in args:
            args["conversation_id"] = conv
        attempt = 0
        while True:
            result = self._rpc("tools/call",
                               {"name": name, "arguments": args})
            try:
                return self._tool_result(result, name)
            except MekoError as exc:
                # Meko Cloud transient tool errors carry retryable=true
                # (e.g. langfuse_unavailable, verified live 2026-12-21).
                # Bounded backoff; quota/validation errors never retry.
                text = str(exc).lower()
                if attempt >= self.retry_max or (
                        "retryable" not in text
                        and "langfuse_unavailable" not in text):
                    raise
                self.sleeper(self.retry_base_delay * (2 ** attempt))
                attempt += 1

    @staticmethod
    def _tool_result(result, name):
        if result is None:
            return {}
        if isinstance(result, dict) and result.get("isError"):
            detail = ""
            content = result.get("content")
            if isinstance(content, list):
                detail = "\n".join(
                    c.get("text", "") for c in content
                    if isinstance(c, dict) and c.get("type") == "text").strip()
            raise MekoError(
                f"Meko tool {name} returned an error: {detail or result}")
        # structuredContent is the typed payload; text content is a
        # human-readable rendering of it. Prefer the structured form.
        if isinstance(result, dict) and result.get("structuredContent") is not None:
            payload = result["structuredContent"]
            # Local OSS Meko (verified 1.20261215.0) wraps the payload as
            # {"result": "<json string>"}; unwrap + parse it, and surface
            # a top-level error object instead of returning it as success.
            if isinstance(payload, dict) and isinstance(
                    payload.get("result"), str):
                try:
                    parsed = json.loads(payload["result"])
                except json.JSONDecodeError:
                    parsed = None
                if isinstance(parsed, (dict, list)):
                    payload = parsed
            if isinstance(payload, dict) and payload.get("error"):
                raise MekoError(
                    f"Meko tool {name} returned an error: "
                    f"{payload.get('error')} {payload.get('detail', '')} "
                    f"retryable={payload.get('retryable')}".strip())
            return payload
        content = result.get("content") if isinstance(result, dict) else None
        if isinstance(content, list):
            texts = [c.get("text", "") for c in content
                     if isinstance(c, dict) and c.get("type") == "text"]
            joined = "\n".join(t for t in texts if t)
            if joined:
                try:
                    parsed = json.loads(joined)
                except json.JSONDecodeError:
                    return {"text": joined}
                if isinstance(parsed, dict) and parsed.get("error"):
                    raise MekoError(
                        f"Meko tool {name} returned an error: "
                        f"{parsed.get('error')} "
                        f"{parsed.get('detail', '')} "
                        f"retryable={parsed.get('retryable')}".strip())
                return parsed
        return result

    def _rest(self, method, path, body=None):
        status, _headers, raw = self._request_with_retry(
            method, self.rest_base + path, self._headers(),
            json.dumps(body).encode("utf-8") if body is not None else None)
        data = self._parse_body(raw) if raw else {}
        if status >= 400:
            code = message = ""
            if isinstance(data, dict) and isinstance(data.get("error"), dict):
                code = data["error"].get("code", "")
                message = data["error"].get("message", "")
            raise MekoError(f"Meko REST {method} {path} failed "
                            f"(HTTP {status}) {code} {message}".strip())
        return data.get("data", data) if isinstance(data, dict) else data

    # -- datapack management (REST) -------------------------------------- #
    def list_datapacks(self, limit=100):
        return self._rest("GET", f"/datapacks?limit={limit}")

    def create_datapack(self, name, description="AttackerTrail fraud memory"):
        data = self._rest("POST", "/datapacks",
                          {"name": name, "description": description})
        datapack_id = _extract_id(data, ("datapack_id", "id"))
        if not datapack_id:
            raise MekoError(
                "Meko created a datapack but returned no datapack_id; "
                f"refusing to guess one. Raw result: {str(data)[:300]}")
        self.datapack_id = datapack_id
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
            pack_name = str(pack.get("name") or pack.get("datapack_name")
                            or "") if isinstance(pack, dict) else ""
            if isinstance(pack, dict) and pack_name.lower().startswith(name):
                datapack_id = _extract_id(pack, ("datapack_id", "id"))
                if not datapack_id:
                    continue
                self.datapack_id = datapack_id
                return {"datapack_id": self.datapack_id, "created": False,
                        "reused": True, "source": "existing datapack"}
        created = self.create_datapack(name)
        return {"datapack_id": self.datapack_id, "created": True,
                "reused": False, "source": "created on startup",
                "raw": created}

    # -- memory ---------------------------------------------------------- #
    def add_memory(self, text, author, scope="private", tags=None, metadata=None, conversation_id=None):
        """Add a memory; ``scope="shared"`` also promotes it.

        Meko memories start private to the writing user/agent namespace;
        only promotion moves one into the datapack's shared knowledge
        layer. A metadata ``scope`` tag alone changes nothing, so a shared
        write that is not promoted would be invisible to other agents.
        Fail-closed: no parseable memory id -> MekoError, never a locally
        invented id that promotion/recall could never resolve.
        """
        _gov_require(author, "write_shared" if scope == "shared" else "write_private")
        args = {
            "text": text,
            "agent_id": author,
            # Meko Cloud (verified live 2026-12-21) requires metadata as
            # a JSON string; local OSS also accepts the string form.
            "metadata": json.dumps(
                {**(metadata or {}), "scope": scope, "tags": tags or [],
                 "author": author, "source": "attackertrail"},
                sort_keys=True),
        }
        # Real Meko (verified local OSS 1.20261215.0) requires the stored
        # conversation_id on memory_add: conversation_id_required otherwise.
        conv = conversation_id or getattr(self, "_conversation_id", None)
        if conv:
            args["conversation_id"] = conv
        result = self.call_tool("memory_add", args)
        mem_id = _extract_id(result, ("memory_id", "id"))
        if not mem_id:
            raise MekoError(
                "Meko memory_add returned no memory id; refusing to invent "
                f"one (promotion would silently target nothing). "
                f"Raw result: {str(result)[:300]}")
        promoted = False
        if scope == "shared":
            self.promote_memory(mem_id, actor=author)
            promoted = True
        return {"id": mem_id, "text": text, "author": author, "scope": scope,
                "tags": list(tags or []), "metadata": dict(metadata or {}),
                "promoted": promoted, "raw": result}

    @staticmethod
    def _normalize_hits(result):
        """Normalize MCP search results to hits tagged by ``kind``.

        ``context_search`` returns separate memory / knowledge_base /
        conversation buckets (each a list, or a dict wrapping
        results/items/hits/documents/chunks); promoted memories may
        surface in the knowledge bucket, so bucket origin is preserved as
        ``kind`` but never used to discard a hit. ``match_quality`` /
        ``agent_hint`` (top-level or per-hit), author and created_at are
        preserved for provenance. ``scope`` is None when metadata did not
        round-trip (unknown), distinct from a known private scope. Note
        the metadata scope records write intent: a trail written private
        then promoted still carries scope="private" metadata, so scope
        filtering is a convention check, not the sharing boundary —
        promotion is.
        """
        top = result if isinstance(result, dict) else {}
        top_data = top.get("data") if isinstance(top.get("data"), dict) else {}
        top_quality = top.get("match_quality") or top_data.get("match_quality")
        top_hint = top.get("agent_hint") or top_data.get("agent_hint")

        def bucket_items(value):
            if isinstance(value, list):
                return value
            if isinstance(value, dict):
                for key in ("results", "items", "hits", "memories",
                            "documents", "chunks", "data"):
                    nested = value.get(key)
                    if isinstance(nested, list):
                        return nested
                    if isinstance(nested, dict):
                        found = bucket_items(nested)
                        if found:
                            return found
            return []

        tagged = []  # (item, kind)

        def collect(source):
            found_any = False
            for bucket, kind in (("memory", "memory"),
                                 ("memories", "memory"),
                                 ("knowledge_base", "knowledge"),
                                 ("knowledge", "knowledge"),
                                 ("documents", "knowledge"),
                                 ("conversation", "conversation"),
                                 ("conversations", "conversation")):
                if bucket in source:
                    items = bucket_items(source[bucket])
                    if items:
                        found_any = True
                        tagged.extend((item, kind) for item in items)
            return found_any

        if isinstance(result, dict):
            # Real Meko context_search shape (verified local OSS):
            # {"results": {"knowledge_base": [...], "memory": [...]}}
            results_obj = result.get("results")
            if isinstance(results_obj, dict):
                collect(results_obj)
            if not tagged and not collect(result) and top_data:
                collect(top_data)
            if not tagged:
                for key in ("results", "items", "data", "hits", "chunks"):
                    items = bucket_items(result.get(key))
                    if items:
                        kind = "knowledge" if key == "chunks" else "memory"
                        tagged = [(item, kind) for item in items]
                        break
        elif isinstance(result, list):
            tagged = [(item, "memory") for item in result]

        hits = []
        for item, kind in tagged:
            if not isinstance(item, dict):
                continue
            meta = item.get("metadata") or {}
            if isinstance(meta, str):
                try:
                    meta = json.loads(meta)
                except json.JSONDecodeError:
                    meta = {}
            if not isinstance(meta, dict):
                meta = {}
            nested_doc = item.get("document") if isinstance(
                item.get("document"), dict) else {}
            text = (item.get("text") or item.get("content")
                    or item.get("chunk_text") or item.get("chunk")
                    or item.get("snippet")
                    or item.get("body") or nested_doc.get("text") or "")
            if not text and isinstance(item.get("memory"), str):
                text = item["memory"]
            elif not text and isinstance(item.get("memory"), dict):
                text = item["memory"].get("text", "")
            score = item.get("score", item.get("relevance",
                                               item.get("similarity", 0.0)))
            try:
                score = float(score)
            except (TypeError, ValueError):
                score = 0.0
            hits.append({
                "id": _extract_id(item, ("memory_id", "document_id",
                                         "chunk_id", "id")),
                "document_id": item.get("document_id")
                               or nested_doc.get("id") or "",
                "text": text,
                "title": (item.get("title") or item.get("name")
                          or item.get("document_title")
                          or nested_doc.get("title") or meta.get("title")),
                "author": (item.get("author") or item.get("created_by")
                           or item.get("agent_id") or meta.get("author")
                           or meta.get("agent_id") or "meko"),
                "created_at": (item.get("created_at") or item.get("createdAt")
                               or item.get("timestamp")
                               or meta.get("created_at")),
                "scope": ("shared" if meta.get("type") in (
                    "attacker-fingerprint", "benign-clearance",
                    "learning-feedback")
                    else meta.get("scope", item.get("scope"))),
                "tags": meta.get("tags") or item.get("tags") or [],
                "metadata": meta,
                "relevance": score,
                "kind": kind,
                "match_quality": item.get("match_quality") or top_quality,
                "agent_hint": item.get("agent_hint") or top_hint,
            })
        return hits

    def search_memories(self, query, limit=5, scope=None, reader=None):
        result = self.call_tool("memory_search", {
            "query": query, "limit": max(limit, WIDE_FETCH_LIMIT),
            "agent_id": reader or "attackertrail",
        })
        hits = _dedupe_hits(self._normalize_hits(result))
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
        not come back from memory_search alone. No scope filtering here:
        promoted trails carry stale scope="private" write-intent metadata,
        so filtering would discard exactly what recall must find.
        """
        result = self.call_tool("context_search", {
            "query": query, "limit": max(limit, WIDE_FETCH_LIMIT),
            "agent_id": agent_id or reader or "attackertrail"})
        hits = _dedupe_hits(self._normalize_hits(result))
        # Meko Cloud (verified live 2026-12-21): promoted trails live in
        # the knowledge layer with relevance 0.0, while private findings
        # fill the memory bucket with higher scores. A plain [:limit]
        # cut after bucket-ordered normalization discards every trail.
        # Reserve up to half the slots for knowledge hits, fill the rest
        # by relevance, then present the selection by relevance.
        knowledge = [h for h in hits if h.get("kind") == "knowledge"]
        others = [h for h in hits if h.get("kind") != "knowledge"]
        knowledge.sort(key=lambda h: h.get("relevance") or 0, reverse=True)
        others.sort(key=lambda h: h.get("relevance") or 0, reverse=True)
        reserved = knowledge[:max(1, limit // 2)] if knowledge else []
        selected = reserved + others[:limit - len(reserved)]
        if len(selected) < limit:
            selected += knowledge[len(reserved):limit - len(selected)]
        selected.sort(key=lambda h: h.get("relevance") or 0, reverse=True)
        return selected[:limit]

    def promote_memory(self, memory_id, actor="risk-arbiter"):
        _gov_require(actor, "promote")
        if not memory_id:
            raise MekoError("promote_memory called with no memory id.")
        args = {"memory_ids": [memory_id], "agent_id": actor}
        # Real Meko requires conversation_id here too (verified local OSS).
        if getattr(self, "_conversation_id", None):
            args["conversation_id"] = self._conversation_id
        result = self.call_tool("memory_promote", args)
        return {"id": memory_id, "scope": "shared", "promoted_by": actor,
                "raw": result}

    def promote_memories_rest(self, memory_ids):
        """Utility/fallback only — engine promotes via MCP memory_promote."""
        return self._rest("POST", "/promote-memories", {
            "datapack_id": self.datapack_id, "memory_ids": list(memory_ids)})

    # -- knowledge ------------------------------------------------------- #
    def add_knowledge(self, title, text, tags=None):
        """Upload a playbook doc into the searchable knowledge base.

        Flow (official docs): ``knowledgebase_upload_document`` with
        filename / size / content_hash (SHA-256) / content_head_base64
        (first 3072 bytes) returns a presigned URL; POST the exact bytes
        there (no Authorization header — presigned URLs carry their own
        auth, and our API key must not leak to the storage host); then
        poll ``knowledgebase_document_status`` until indexed.

        Defensive about contract details not yet verified live (exact
        response field names / status strings): several spellings are
        accepted, a document_id without a URL is polled directly, and a
        still-indexing document is returned honestly as ``pending``
        rather than claimed ready. No URL and no document id, a failed
        byte POST, or an explicit failed status raise MekoError. The
        engine catches seeding failures and continues without playbooks.
        """
        body_text = f"# {title}\n\n{text}\n"
        if tags:
            body_text += f"\nTags: {', '.join(tags)}\n"
        content = body_text.encode("utf-8")
        digest = hashlib.sha256(content).hexdigest()
        cached = self._knowledge_cache.get(digest)
        if cached is not None:
            return dict(cached)
        filename = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-") + ".md"
        result = self.call_tool("knowledgebase_upload_document", {
            "filename": filename,
            "size": len(content),
            "content_hash": digest,
            "content_head_base64": base64.b64encode(
                content[:KNOWLEDGE_HEAD_BYTES]).decode("ascii"),
        })
        document_id = _extract_id(result, ("document_id", "doc_id", "id"))
        upload_url = _extract_field(
            result, ("upload_url", "presigned_url", "presignedUrl",
                     "put_url", "url"))
        if not upload_url and isinstance(result, dict) \
                and isinstance(result.get("text"), str):
            match = re.search(r"https?://[^\s\"']+", result["text"])
            upload_url = match.group(0) if match else ""
        already_uploaded = bool(
            isinstance(result, dict) and result.get("already_uploaded"))
        if not upload_url and not document_id and not already_uploaded:
            raise MekoError(
                "Meko knowledgebase_upload_document returned neither a "
                "presigned upload URL nor a document id; the playbook was "
                f"NOT stored as searchable knowledge. Raw result: "
                f"{str(result)[:300]}")
        if upload_url:
            method = (_extract_field(result, ("upload_method", "method"))
                      or "POST").upper()
            if method not in ("POST", "PUT"):
                method = "POST"
            extra_headers = {}
            if isinstance(result, dict):
                for container in (result, result.get("data") or {},
                                  result.get("upload") or {}):
                    if isinstance(container, dict) and isinstance(
                            container.get("headers"), dict):
                        extra_headers = {
                            k: v for k, v in container["headers"].items()
                            if k.lower() != "authorization"}
                        break
            # Real Meko requires the byte upload as multipart/form-data
            # with the document in the "file" field. Meko Cloud
            # (verified live 2026-12-21) returns an S3 presigned POST:
            # every entry in "fields" (key, policy, signature, ...) must
            # be a form field before the file field, or S3 rejects it.
            form_fields = {}
            if isinstance(result, dict):
                for container in (result, result.get("data") or {},
                                  result.get("upload") or {}):
                    if isinstance(container, dict) and isinstance(
                            container.get("fields"), dict):
                        form_fields = container["fields"]
                        break
            boundary = "attackertrail-" + digest[:24]
            parts = []
            for field_name, field_value in form_fields.items():
                parts.append(
                    f"--{boundary}\r\n"
                    f'Content-Disposition: form-data; '
                    f'name="{field_name}"\r\n\r\n'
                    f"{field_value}\r\n")
            upload_body = "".join(parts).encode() + (
                f"--{boundary}\r\n"
                f'Content-Disposition: form-data; name="file"; '
                f'filename="{filename}"\r\n'
                "Content-Type: text/markdown\r\n\r\n").encode() \
                + content + f"\r\n--{boundary}--\r\n".encode()
            headers = {"User-Agent": USER_AGENT,
                       "Content-Type": f"multipart/form-data; boundary={boundary}",
                       **extra_headers}
            status, _resp_headers, raw = self._request_with_retry(
                method, upload_url, headers, upload_body)
            if status >= 400:
                raise MekoError(
                    f"Meko knowledge upload byte {method} failed "
                    f"(HTTP {status}): "
                    f"{raw.decode('utf-8', 'replace')[:300]}")
        # Never retain presigned upload fields/URL (they carry a
        # signature); keep only non-secret result metadata.
        safe_raw = {k: v for k, v in result.items()
                    if k not in ("fields", "url", "upload_url",
                                 "presigned_url", "presignedUrl",
                                 "put_url", "key")} \
            if isinstance(result, dict) else {}
        doc = {"id": document_id or digest[:16], "document_id": document_id,
               "title": title, "text": text, "tags": list(tags or []),
               "filename": filename, "content_hash": digest,
               "size_bytes": len(content), "knowledge_status": "uploaded",
               "raw": safe_raw}
        if document_id:
            doc["knowledge_status"] = self._poll_knowledge_status(document_id, doc)
        elif already_uploaded:
            # Meko Cloud: same content hash already in the datapack,
            # returned with an empty upload URL. Not a failure.
            doc["knowledge_status"] = "uploaded-unverified"
            doc["status_note"] = ("Meko reported already_uploaded for "
                                  "this content hash; indexing not "
                                  "polled (no document_id returned)")
        else:
            doc["knowledge_status"] = "uploaded-unverified"
            doc["status_note"] = ("upload accepted but no document_id was "
                                  "returned, so indexing could not be polled")
        if doc["knowledge_status"] in ("ready", "uploaded-unverified"):
            self._knowledge_cache[digest] = dict(doc)
        return doc

    def _poll_knowledge_status(self, document_id, doc):
        """Poll indexing status; returns ready / pending / unverified."""
        last_status = ""
        for attempt in range(self.knowledge_poll_attempts):
            if attempt:
                self.sleeper(self.knowledge_poll_interval)
            try:
                result = self.call_tool("knowledgebase_document_status", {
                    "document_id": document_id})
            except MekoError as exc:
                # Bytes were accepted; a status-tool contract mismatch must
                # not be reported as "not uploaded", nor as "ready".
                doc["status_note"] = f"status poll failed: {exc}"
                return "uploaded-unverified"
            status_text = _extract_field(
                result, ("status", "state", "indexing_status",
                         "document_status")).lower()
            last_status = status_text or last_status
            if status_text in _KB_READY:
                return "ready"
            if status_text in _KB_FAILED:
                raise MekoError(
                    f"Meko knowledge document {document_id} indexing "
                    f"failed (status {status_text!r}).")
            # pending / processing / unknown spelling: keep polling.
        doc["status_note"] = (
            f"still indexing after {self.knowledge_poll_attempts} polls "
            f"(last status {last_status or 'unknown'!r}); it may become "
            "searchable shortly — not claimed ready")
        return "pending"

    def search_knowledge(self, query, limit=3, reader=None):
        result = self.call_tool("knowledgebase_search", {
            "query": query, "limit": max(limit, WIDE_FETCH_LIMIT),
            "agent_id": reader or "attackertrail"})
        hits = _dedupe_hits(self._normalize_hits(result))
        for hit in hits:
            hit["kind"] = "knowledge"
            if not hit.get("title"):
                hit["title"] = (hit["text"] or "Knowledge")[:80]
        return hits[:limit]

    # -- conversations --------------------------------------------------- #
    def create_conversation(self, title, agent_id="attackertrail"):
        result = self.call_tool("conversation_create", {
            "agent_id": agent_id, "title": title,
            "session_id": _short_id("attackertrail")})
        conv_id = _extract_id(result, ("conversation_id", "id"))
        if not conv_id:
            # Fail closed: the engine catches this and records the trace
            # locally, instead of posting turns to a guessed conversation.
            raise MekoError(
                "Meko conversation_create returned no conversation id; "
                f"refusing to invent one. Raw result: {str(result)[:300]}")
        self._conversation_id = conv_id
        return {"id": conv_id, "title": title, "agent_id": agent_id,
                "raw": result}

    def add_conversation_message(self, conversation_id, input_text, output_text,
                                 agent_id="attackertrail", reasoning=None):
        if not conversation_id:
            raise MekoError(
                "add_conversation_message called with no conversation id.")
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
        # Artifacts are content-addressed by SHA-256, so the computed
        # digest is a verifiable address even if the server omits it;
        # id_source says which one we are reporting. (Unlike memory ids,
        # nothing here is invented.)
        art_id = _extract_id(result, ("id", "artifact_id", "content_hash",
                                      "hash"))
        return {"id": art_id or digest, "filename": filename,
                "content_type": content_type, "sha256": digest,
                "content_hash": digest,
                "id_source": "server" if art_id else "computed-sha256",
                "size_bytes": len(content), "raw": result}

    def get_artifact(self, content_hash):
        """Fetch an artifact by content hash (artifact_get)."""
        if not content_hash:
            raise MekoError("get_artifact called with no content hash.")
        return self.call_tool("artifact_get", {"content_hash": content_hash})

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

    def record_feedback(self, case_id, decision, signal_keys, note="", conversation_id=None, actor="human-analyst"):
        """Analyst verdict: shared (promoted) feedback memory + weights.

        The verdict memory is written with scope="shared", which promotes
        it into the shared knowledge layer — a metadata tag alone would
        leave it private to the analyst namespace and invisible to other
        agents. Weights are applied only after the shared write succeeds,
        so a failed write can be retried without double-learning.
        """
        _gov_require(actor, "feedback")
        delta = {"block": 0.06, "escalate": 0.03, "allow": -0.08}.get(decision, 0.0)
        changed = {}
        for key in signal_keys or []:
            old = self._weights.get(key, 1.0)
            new = round(min(1.30, max(0.70, old + delta)), 4)
            changed[key] = {"from": old, "to": new}
        mem = self.add_memory(
            f"Analyst verdict on case {case_id}: {decision}. {note} "
            f"Learning weight changes: {json.dumps(changed)}",
            author="human-analyst", scope="shared",
            tags=["learning", "verdict", decision],
            metadata={"type": "learning-feedback", "case_id": case_id},
            conversation_id=conversation_id)
        for key, change in changed.items():
            self._weights[key] = change["to"]
        return {"case_id": case_id, "decision": decision, "note": note,
                "weights_changed": changed, "at": _now(),
                "memory_id": mem["id"], "scope": "shared", "promoted": True}

    def learning_weights(self):
        return dict(self._weights)

    def status(self):
        return {"mode": self.mode, "datapack": self.datapack_id or "(not set)",
                "deployment": self.deployment, "is_local": self.is_local,
                "mcp_url": self.mcp_url, "rest_base": self.rest_base,
                "learning_weights": self.learning_weights()}


def store_from_env():
    """Meko mode iff a key or an explicit MCP endpoint is configured.

    ``MEKO_MCP_URL`` alone (local open-source Meko, e.g.
    http://127.0.0.1:7777/mcp) selects Meko mode without a key;
    ``MEKO_REST_BASE`` overrides the REST base alongside it. Otherwise
    demo mode, which needs neither.
    """
    if os.environ.get("MEKO_API_KEY") or os.environ.get("MEKO_MCP_URL"):
        return MekoContextStore()
    return LocalContextStore()

#!/usr/bin/env python3
"""AttackerTrail — ContextCon theme 03: Agentic fraud detection.

Run with zero installs (Python 3.10+ standard library only):

    python3 app.py            # http://127.0.0.1:8765

Demo mode (default) needs no account or key and uses synthetic data only.
Set MEKO_API_KEY + MEKO_DATAPACK_ID to run the same agents against a real
Meko datapack (see README "Meko setup").
"""
from __future__ import annotations

import copy
import gzip
import hashlib
import json
import os
import re
import sys
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from attackertrail.context_store import MekoError, store_from_env
from attackertrail.engine import Engine, VerdictLockedError
from attackertrail.scenarios import list_scenarios

ROOT = Path(__file__).resolve().parent
STATIC = ROOT / "static"
CONTENT_TYPES = {".html": "text/html; charset=utf-8",
                 ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8",
                 ".mp3": "audio/mpeg"}
# Static assets that may be cached by the browser (index.html stays fresh).
CACHEABLE_SUFFIXES = {".css", ".js", ".mp3"}
GZIP_SUFFIXES = {".html", ".css", ".js"}
CSP = ("default-src 'self'; img-src 'self' data:; media-src 'self'; "
       "style-src 'self' 'unsafe-inline'; script-src 'self'; "
       "frame-ancestors 'none'; base-uri 'self'; form-action 'self'; "
       "object-src 'none'")
ALLOWED_HOSTS = {"127.0.0.1", "localhost"}
_HOST_RE = re.compile(r"^(127\.0\.0\.1|localhost)(?::(\d{1,5}))?$",
                      re.IGNORECASE)
_RANGE_RE = re.compile(r"^bytes=(\d*)-(\d*)$")
MAX_NOTE_CHARS = 500

engine = Engine(store_from_env())
# ThreadingHTTPServer + one shared Engine: serialize engine access so
# concurrent judge clicks / resets cannot interleave case state. The lock
# is held only around engine calls — never while reading a request body
# or serving static files / health, so a slow client cannot block others.
ENGINE_LOCK = threading.RLock()
MAX_BODY_BYTES = 64 * 1024


class Handler(BaseHTTPRequestHandler):
    # No server_version/sys_version: send_response is overridden below so
    # no Server header (and no Python version) is ever sent.
    timeout = 10  # socket timeout: slow-loris bodies cannot hang a thread

    # -- helpers --------------------------------------------------------- #
    def log_message(self, fmt, *args):  # keep console clean
        pass

    def send_response(self, code, message=None):
        self.log_request(code)
        self.send_response_only(code, message)
        self.send_header("Date", self.date_time_string())

    def _send(self, status, body, content_type="application/json",
              headers=None, head=False):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, default=str).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        if content_type:
            self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Content-Security-Policy", CSP)
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "DENY")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        if body and not head:
            try:
                self.wfile.write(body)
            except OSError:
                pass  # client went away mid-response; nothing to fix

    def _error(self, status, message, headers=None, head=False):
        self._send(status, {"error": message}, headers=headers, head=head)

    def _json_body(self):
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise ValueError("invalid Content-Length")
        if length < 0 or length > MAX_BODY_BYTES:
            raise ValueError("request body too large")
        raw = self.rfile.read(length) if length else b"{}"
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except (json.JSONDecodeError, UnicodeDecodeError):
            raise ValueError("request body must be valid JSON")
        if not isinstance(body, dict):
            raise ValueError("request body must be a JSON object")
        return body

    def _post_guard(self):
        """Reject cross-origin / non-JSON POSTs. Returns (status, msg)."""
        host = (self.headers.get("Host") or "").strip()
        match = _HOST_RE.match(host)
        if not match or (match.group(2) and int(match.group(2)) > 65535):
            return 403, "forbidden host"
        if (self.headers.get("Sec-Fetch-Site") or "").strip().lower() \
                == "cross-site":
            return 403, "cross-site requests are not allowed"
        origin = (self.headers.get("Origin") or "").strip()
        if origin:
            parsed = urlparse(origin)
            if parsed.scheme not in ("http", "https") or \
                    parsed.netloc.lower() != host.lower():
                return 403, "cross-origin requests are not allowed"
        ctype = (self.headers.get("Content-Type") or "") \
            .split(";")[0].strip().lower()
        if ctype != "application/json":
            return 415, "Content-Type must be application/json"
        return None

    @staticmethod
    def _require_str(body, key, default=""):
        value = body.get(key, default)
        if not isinstance(value, str):
            raise ValueError(f"{key} must be a string")
        return value

    # -- routes ---------------------------------------------------------- #
    def do_GET(self):
        self._do_GET(head=False)

    def do_HEAD(self):
        # HEAD mirrors GET for static files, health and status only
        # (no side-effecting routes such as export).
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path == "/" or path.startswith("/static/") or \
                path in ("/api/health", "/api/status"):
            return self._do_GET(head=True)
        return self._error(404, f"not found: {path}", head=True)

    def _do_GET(self, head=False):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if path == "/":
                return self._static("index.html", head=head)
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):], head=head)
            if path == "/api/health":
                # Outside the engine lock: must answer even while a slow
                # POST body is still arriving.
                return self._send(200, {"ok": True, "app": "AttackerTrail",
                                        "mode": engine.store.mode,
                                        "synthetic_data": True}, head=head)
            if path == "/api/status":
                with ENGINE_LOCK:
                    status = copy.deepcopy(engine.store.status())
                    status.update({
                        "app": "AttackerTrail",
                        "theme": "ContextCon 03 — Agentic fraud detection: "
                                 "Remember the Attacker",
                        "synthetic_data": True,
                        "cases_run": len(engine.cases),
                    })
                return self._send(200, status, head=head)
            if path == "/api/scenarios":
                return self._send(200, {"scenarios": list_scenarios()},
                                  head=head)
            if path.startswith("/api/case/"):
                case_id = path[len("/api/case/"):]
                with ENGINE_LOCK:
                    case = engine.cases.get(case_id)
                    case = copy.deepcopy(case) if case is not None else None
                if case is None:
                    return self._error(404, f"unknown case: {case_id}",
                                       head=head)
                return self._send(200, case, head=head)
            if path.startswith("/api/export/"):
                case_id = path[len("/api/export/"):]
                fmt = parse_qs(parsed.query).get("format", ["md"])[0]
                if fmt not in ("md", "json"):
                    return self._error(400, "format must be md or json",
                                       head=head)
                with ENGINE_LOCK:
                    content, filename, ctype, artifact = \
                        engine.export_artifact(case_id, fmt)
                return self._send(200, content, ctype, {
                    "Content-Disposition":
                        f'attachment; filename="{filename}"',
                    "X-Artifact-Id": str(artifact.get("id", "")),
                    "X-Artifact-Sha256": str(artifact.get("sha256", "")),
                }, head=head)
            return self._error(404, f"not found: {path}", head=head)
        except KeyError as exc:
            return self._error(404, str(exc).strip("'"), head=head)
        except MekoError as exc:
            return self._error(502, str(exc), head=head)
        except Exception:
            traceback.print_exc()  # server-side only; never leak internals
            return self._error(500, "internal error", head=head)

    def do_POST(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        guard = self._post_guard()
        if guard:
            return self._error(*guard)
        try:
            # Parse (and validate) the body BEFORE taking the engine lock,
            # so a slow body cannot block health/static/other requests.
            body = self._json_body()
            if path == "/api/run":
                scenario_id = self._require_str(body, "scenario_id")
                mode = self._require_str(body, "mode", "shared")
                with ENGINE_LOCK:
                    case = engine.run(scenario_id, mode)
                return self._send(200, case)
            if path == "/api/verdict":
                case_id = self._require_str(body, "case_id")
                decision = self._require_str(body, "decision")
                note = self._require_str(body, "note")
                if len(note) > MAX_NOTE_CHARS:
                    raise ValueError(
                        f"note must be at most {MAX_NOTE_CHARS} characters")
                with ENGINE_LOCK:
                    case = engine.verdict(case_id, decision, note)
                return self._send(200, case)
            if path == "/api/reset":
                with ENGINE_LOCK:
                    self._reset_engine()
                    status = engine.store.status()
                return self._send(200, {"reset": True, "status": status})
            return self._error(404, f"not found: {path}")
        except VerdictLockedError as exc:
            return self._error(409, str(exc))
        except KeyError as exc:
            return self._error(404, str(exc).strip("'"))
        except ValueError as exc:
            return self._error(400, str(exc))
        except MekoError as exc:
            return self._error(502, str(exc))
        except Exception:
            traceback.print_exc()  # server-side only; never leak internals
            return self._error(500, "internal error")

    @staticmethod
    def _reset_engine():
        # Demo convenience: fresh local datapack. In Meko mode this only
        # clears local case state; remote memories are governed by the
        # datapack owner and are not deleted here. The ensured datapack
        # id and knowledge-seeded flag carry over so reset does not
        # re-create/re-seed remote resources. Caller holds ENGINE_LOCK.
        global engine
        old_store, old_seeded = engine.store, engine._seeded
        new_store = store_from_env()
        if getattr(old_store, "mode", "") == "meko" and \
                getattr(new_store, "mode", "") == "meko":
            if not new_store.datapack_id:
                new_store.datapack_id = old_store.datapack_id
            engine = Engine(new_store, seeded=old_seeded)
        else:
            engine = Engine(new_store)

    def _method_not_allowed(self):
        self._error(405, "method not allowed",
                    headers={"Allow": "GET, POST, HEAD"})

    do_PUT = _method_not_allowed
    do_DELETE = _method_not_allowed
    do_OPTIONS = _method_not_allowed
    do_PATCH = _method_not_allowed
    do_TRACE = _method_not_allowed

    def _static(self, name, head=False):
        # Serve only files inside static/ (no path traversal).
        target = (STATIC / name).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            return self._error(404, f"not found: {name}", head=head)
        data = target.read_bytes()
        ctype = CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        cacheable = target.suffix in CACHEABLE_SUFFIXES
        headers = {"Accept-Ranges": "bytes",
                   "Cache-Control": "public, max-age=3600" if cacheable
                   else "no-store"}
        etag = None
        if cacheable:
            etag = '"' + hashlib.sha256(data).hexdigest()[:32] + '"'
            headers["ETag"] = etag

        range_header = (self.headers.get("Range") or "").strip()
        accept_encoding = (self.headers.get("Accept-Encoding") or "").lower()
        wants_gzip = (target.suffix in GZIP_SUFFIXES and not range_header
                      and "gzip" in [t.split(";")[0].strip()
                                     for t in accept_encoding.split(",")])
        if target.suffix in GZIP_SUFFIXES:
            headers["Vary"] = "Accept-Encoding"
        if wants_gzip and etag:
            # Strong ETags must differ per representation.
            headers["ETag"] = etag[:-1] + '-gz"'

        if etag:
            inm = (self.headers.get("If-None-Match") or "").strip()
            candidates = [t.strip().removeprefix("W/")
                          for t in inm.split(",") if t.strip()]
            if "*" in candidates or headers["ETag"] in candidates:
                return self._send(304, b"", None, headers, head=head)

        if range_header:
            match = _RANGE_RE.match(range_header)
            size = len(data)
            start = end = None
            if match and (match.group(1) or match.group(2)):
                if match.group(1) == "":  # suffix: last N bytes
                    count = int(match.group(2))
                    if count > 0:
                        start, end = max(0, size - count), size - 1
                else:
                    start = int(match.group(1))
                    end = int(match.group(2)) if match.group(2) else size - 1
                    end = min(end, size - 1)
                    if start > end or start >= size:
                        start = None
            if start is None:
                return self._error(
                    416, "range not satisfiable",
                    headers={"Content-Range": f"bytes */{size}"}, head=head)
            headers["Content-Range"] = f"bytes {start}-{end}/{size}"
            return self._send(206, data[start:end + 1], ctype, headers,
                              head=head)

        if wants_gzip:
            headers["Content-Encoding"] = "gzip"
            data = gzip.compress(data, mtime=0)
        return self._send(200, data, ctype, headers, head=head)


def _parse_port(raw):
    try:
        port = int(raw)
    except (TypeError, ValueError):
        raise ValueError(
            f"PORT must be a number between 0 and 65535, got {raw!r}. "
            "Example: PORT=8765 python3 app.py") from None
    if not 0 <= port <= 65535:
        raise ValueError(
            f"PORT must be between 0 and 65535, got {port}. "
            "Example: PORT=8765 python3 app.py")
    return port


def make_server(port=None, host="127.0.0.1"):
    if port is None:
        port = _parse_port(os.environ.get("PORT", "8765"))
    return ThreadingHTTPServer((host, port), Handler)


def main():
    try:
        server = make_server()
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 2
    if engine.store.mode == "meko":
        # Key present: ensure a datapack exists (REST list/reuse/create)
        # when MEKO_DATAPACK_ID is unset. Failure is reported, not fatal —
        # the UI status badge shows the datapack state either way.
        try:
            ensured = engine.store.ensure_datapack()
            print(f"Meko datapack ready: {ensured['datapack_id']} "
                  f"({ensured['source']})")
        except MekoError as exc:
            print(f"WARNING: could not ensure Meko datapack: {exc}")
    host, port = server.server_address[:2]
    mode = engine.store.mode
    print(f"AttackerTrail running at http://{host}:{port}  "
          f"(mode: {mode}, synthetic data)")
    if mode == "demo":
        print("Demo mode: no key needed. Set MEKO_API_KEY + "
              "MEKO_DATAPACK_ID for a real Meko datapack.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

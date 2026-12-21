#!/usr/bin/env python3
"""AttackerTrail — ContextCon theme 03: Agentic fraud detection.

Run with zero installs (Python 3.10+ standard library only):

    python3 app.py            # http://127.0.0.1:8765

Demo mode (default) needs no account or key and uses synthetic data only.
Set MEKO_API_KEY + MEKO_DATAPACK_ID to run the same agents against a real
Meko datapack (see README "Meko setup").
"""
from __future__ import annotations

import json
import os
import threading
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

engine = Engine(store_from_env())
# ThreadingHTTPServer + one shared Engine: serialize engine access so
# concurrent judge clicks / resets cannot interleave case state.
ENGINE_LOCK = threading.RLock()
MAX_BODY_BYTES = 64 * 1024


class Handler(BaseHTTPRequestHandler):
    server_version = "AttackerTrail/1.0"

    # -- helpers --------------------------------------------------------- #
    def log_message(self, fmt, *args):  # keep console clean
        pass

    def _send(self, status, body, content_type="application/json",
              headers=None):
        if isinstance(body, (dict, list)):
            body = json.dumps(body, default=str).encode("utf-8")
        elif isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Frame-Options", "SAMEORIGIN")
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _error(self, status, message):
        self._send(status, {"error": message})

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

    # -- routes ---------------------------------------------------------- #
    def do_GET(self):
        with ENGINE_LOCK:
            return self._do_GET()

    def _do_GET(self):
        parsed = urlparse(self.path)
        path = parsed.path.rstrip("/") or "/"
        try:
            if path == "/":
                return self._static("index.html")
            if path.startswith("/static/"):
                return self._static(path[len("/static/"):])
            if path == "/api/health":
                return self._send(200, {"ok": True, "app": "AttackerTrail",
                                        "mode": engine.store.mode,
                                        "synthetic_data": True})
            if path == "/api/status":
                status = engine.store.status()
                status.update({
                    "app": "AttackerTrail",
                    "theme": "ContextCon 03 — Agentic fraud detection: "
                             "Remember the Attacker",
                    "synthetic_data": True,
                    "cases_run": len(engine.cases),
                })
                return self._send(200, status)
            if path == "/api/scenarios":
                return self._send(200, {"scenarios": list_scenarios()})
            if path.startswith("/api/case/"):
                case_id = path[len("/api/case/"):]
                case = engine.cases.get(case_id)
                if case is None:
                    return self._error(404, f"unknown case: {case_id}")
                return self._send(200, case)
            if path.startswith("/api/export/"):
                case_id = path[len("/api/export/"):]
                fmt = parse_qs(parsed.query).get("format", ["md"])[0]
                if fmt not in ("md", "json"):
                    return self._error(400, "format must be md or json")
                content, filename, ctype, artifact = engine.export_artifact(
                    case_id, fmt)
                return self._send(200, content, ctype, {
                    "Content-Disposition": f'attachment; filename="{filename}"',
                    "X-Artifact-Id": str(artifact.get("id", "")),
                    "X-Artifact-Sha256": str(artifact.get("sha256", "")),
                })
            return self._error(404, f"not found: {path}")
        except KeyError as exc:
            return self._error(404, str(exc).strip("'"))
        except MekoError as exc:
            return self._error(502, str(exc))
        except Exception as exc:  # never leak a stack trace to the UI
            return self._error(500, f"internal error: {exc}")

    def do_POST(self):
        with ENGINE_LOCK:
            return self._do_POST()

    def _do_POST(self):
        global engine
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            body = self._json_body()
            if path == "/api/run":
                scenario_id = body.get("scenario_id", "")
                mode = body.get("mode", "shared")
                case = engine.run(scenario_id, mode)
                return self._send(200, case)
            if path == "/api/verdict":
                case = engine.verdict(body.get("case_id", ""),
                                      body.get("decision", ""),
                                      body.get("note", ""))
                return self._send(200, case)
            if path == "/api/reset":
                # Demo convenience: fresh local datapack. In Meko mode this
                # only clears local case state; remote memories are governed
                # by the datapack owner and are not deleted here. The
                # ensured datapack id and knowledge-seeded flag carry over
                # so reset does not re-create/re-seed remote resources.
                old_store, old_seeded = engine.store, engine._seeded
                new_store = store_from_env()
                if getattr(old_store, "mode", "") == "meko" and \
                        getattr(new_store, "mode", "") == "meko":
                    if not new_store.datapack_id:
                        new_store.datapack_id = old_store.datapack_id
                    engine = Engine(new_store, seeded=old_seeded)
                else:
                    engine = Engine(new_store)
                return self._send(200, {"reset": True,
                                        "status": engine.store.status()})
            return self._error(404, f"not found: {path}")
        except VerdictLockedError as exc:
            return self._error(409, str(exc))
        except KeyError as exc:
            return self._error(404, str(exc).strip("'"))
        except ValueError as exc:
            return self._error(400, str(exc))
        except MekoError as exc:
            return self._error(502, str(exc))
        except Exception as exc:
            return self._error(500, f"internal error: {exc}")

    def do_HEAD(self):
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path in ("/", "/api/health"):
            body = b"ok" if path == "/api/health" else b""
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()
            return
        self.send_response(404)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _static(self, name):
        # Serve only files inside static/ (no path traversal).
        target = (STATIC / name).resolve()
        if STATIC.resolve() not in target.parents or not target.is_file():
            return self._error(404, f"not found: {name}")
        ctype = CONTENT_TYPES.get(target.suffix, "application/octet-stream")
        return self._send(200, target.read_bytes(), ctype,
                          {"Cache-Control": "no-store"})


def make_server(port=None, host="127.0.0.1"):
    if port is None:
        port = int(os.environ.get("PORT", "8765"))
    return ThreadingHTTPServer((host, port), Handler)


def main():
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
    server = make_server()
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


if __name__ == "__main__":
    main()

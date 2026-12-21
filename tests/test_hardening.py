"""HTTP hardening + canonical-score tests for app.py.

Run:  python3 -m unittest discover -s tests -v
Stdlib only, no external network (loopback server on an ephemeral port).
"""
import gzip
import http.client
import json
import os
import socket
import subprocess
import sys
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class HardeningServerTests(unittest.TestCase):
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

    def request(self, method, path, body=None, headers=None, raw_body=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        data = raw_body
        if body is not None:
            data = json.dumps(body).encode()
        hdrs = {"Content-Type": "application/json"}
        hdrs.update(headers or {})
        conn.request(method, path, body=data, headers=hdrs)
        resp = conn.getresponse()
        payload = resp.read()
        result = (resp.status, dict(resp.getheaders()), payload)
        conn.close()
        return result

    def post(self, path, body, headers=None):
        return self.request("POST", path, body=body, headers=headers)

    # -- canonical scores must not move ---------------------------------- #
    def test_canonical_scores_via_api(self):
        status, _, _ = self.post("/api/reset", {})
        self.assertEqual(status, 200)
        expected = [
            ("case-a", "shared", 80.3, "block", 0),
            ("case-b", "shared", 81.4, "block", 6),
            ("case-b", "baseline", 45.1, "escalate", 0),
            ("case-c", "shared", 13.8, "allow", 0),
            ("case-d", "shared", 50.9, "escalate", 3),
        ]
        for scenario, mode, risk, rec, matched in expected:
            status, _, raw = self.post(
                "/api/run", {"scenario_id": scenario, "mode": mode})
            self.assertEqual(status, 200, (scenario, mode))
            case = json.loads(raw)
            self.assertEqual(case["risk_score"], risk, (scenario, mode))
            self.assertEqual(case["recommendation"], rec, (scenario, mode))
            self.assertEqual(case["fingerprint"]["matched_fields"], matched,
                             (scenario, mode))
            if scenario == "case-b" and mode == "shared":
                fields = case["fingerprint"]["fields"]
                self.assertEqual(len(fields), 6)
                self.assertTrue(all(f["match"] for f in fields))
            if scenario == "case-d":
                self.assertEqual(
                    [f["match"] for f in case["fingerprint"]["fields"]],
                    [False, True, True, False, True, False])

    def test_case_b_before_case_a_is_zero_of_six(self):
        self.post("/api/reset", {})
        status, _, raw = self.post(
            "/api/run", {"scenario_id": "case-b", "mode": "shared"})
        self.assertEqual(status, 200)
        case = json.loads(raw)
        self.assertEqual(case["fingerprint"]["matched_fields"], 0)
        self.assertEqual(case["fingerprint"]["total_fields"], 6)
        # No field matches at all: the UI derives 0/6 chips from this.
        self.assertFalse(any(f["match"]
                             for f in case["fingerprint"]["fields"]))

    # -- POST guards ------------------------------------------------------ #
    def test_cross_origin_post_is_403(self):
        status, _, raw = self.post(
            "/api/run", {"scenario_id": "case-a", "mode": "shared"},
            headers={"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        self.assertIn("error", json.loads(raw))

    def test_sec_fetch_cross_site_is_403(self):
        status, _, _ = self.post(
            "/api/reset", {}, headers={"Sec-Fetch-Site": "cross-site"})
        self.assertEqual(status, 403)

    def test_same_origin_post_is_allowed(self):
        status, _, _ = self.post(
            "/api/reset", {},
            headers={"Origin": f"http://127.0.0.1:{self.port}",
                     "Sec-Fetch-Site": "same-origin"})
        self.assertEqual(status, 200)

    def test_text_plain_post_is_415(self):
        status, _, raw = self.request(
            "POST", "/api/run", raw_body=b"scenario_id=case-a",
            headers={"Content-Type": "text/plain"})
        self.assertEqual(status, 415)
        self.assertIn("application/json", json.loads(raw)["error"])

    def test_bad_host_post_is_403(self):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
        conn.putrequest("POST", "/api/reset", skip_host=True)
        conn.putheader("Host", "evil.example")
        conn.putheader("Content-Type", "application/json")
        body = b"{}"
        conn.putheader("Content-Length", str(len(body)))
        conn.endheaders(body)
        resp = conn.getresponse()
        resp.read()
        conn.close()
        self.assertEqual(resp.status, 403)

    def test_localhost_host_post_is_allowed(self):
        status, _, _ = self.post(
            "/api/reset", {}, headers={"Host": f"localhost:{self.port}"})
        self.assertEqual(status, 200)

    # -- type validation: 400, never 500 --------------------------------- #
    def test_list_scenario_id_is_400(self):
        status, _, raw = self.post(
            "/api/run", {"scenario_id": ["case-a"], "mode": "shared"})
        self.assertEqual(status, 400)
        self.assertIn("scenario_id", json.loads(raw)["error"])

    def test_non_string_decision_and_case_id_are_400(self):
        for body in ({"case_id": ["x"], "decision": "block"},
                     {"case_id": "x", "decision": 3},
                     {"case_id": "x", "decision": "block", "note": None}):
            status, _, _ = self.post("/api/verdict", body)
            self.assertEqual(status, 400, body)

    def test_note_too_long_is_400(self):
        status, _, raw = self.post(
            "/api/verdict",
            {"case_id": "x", "decision": "block", "note": "n" * 501})
        self.assertEqual(status, 400)
        self.assertIn("500", json.loads(raw)["error"])

    def test_note_at_cap_passes_validation(self):
        # 500 chars is allowed; the unknown case then 404s, not 400.
        status, _, _ = self.post(
            "/api/verdict",
            {"case_id": "no-such-case", "decision": "block",
             "note": "n" * 500})
        self.assertEqual(status, 404)

    # -- headers / methods ------------------------------------------------ #
    def test_csp_header_and_no_server_version_leak(self):
        status, headers, _ = self.request("GET", "/api/health")
        self.assertEqual(status, 200)
        csp = headers.get("Content-Security-Policy", "")
        for directive in ("default-src 'self'", "img-src 'self' data:",
                          "media-src 'self'", "script-src 'self'",
                          "frame-ancestors 'none'"):
            self.assertIn(directive, csp)
        server = headers.get("Server", "")
        self.assertNotIn("Python", server)
        self.assertNotRegex(server, r"\d+\.\d+")

    def test_put_delete_options_are_405_json(self):
        for method in ("PUT", "DELETE", "OPTIONS"):
            status, headers, raw = self.request(method, "/api/run")
            self.assertEqual(status, 405, method)
            self.assertIn("error", json.loads(raw))
            self.assertIn("GET", headers.get("Allow", ""))

    def test_head_mirrors_get_for_static_health_status(self):
        for path in ("/static/style.css", "/api/health", "/api/status", "/"):
            g_status, g_headers, g_body = self.request("GET", path)
            h_status, h_headers, h_body = self.request("HEAD", path)
            self.assertEqual(h_status, g_status, path)
            self.assertEqual(h_body, b"", path)
            self.assertEqual(int(h_headers["Content-Length"]), len(g_body),
                             path)
            self.assertEqual(h_headers.get("Content-Type"),
                             g_headers.get("Content-Type"), path)

    # -- static: range / gzip / etag -------------------------------------- #
    def test_range_request_is_206(self):
        status, headers, raw = self.request(
            "GET", "/static/storytelling-a-detective.mp3",
            headers={"Range": "bytes=0-99"})
        self.assertEqual(status, 206)
        self.assertEqual(len(raw), 100)
        self.assertRegex(headers.get("Content-Range", ""),
                         r"^bytes 0-99/\d+$")
        self.assertEqual(headers.get("Accept-Ranges"), "bytes")

    def test_suffix_range_request(self):
        status, headers, raw = self.request(
            "GET", "/static/style.css", headers={"Range": "bytes=-10"})
        self.assertEqual(status, 206)
        self.assertEqual(len(raw), 10)

    def test_gzip_static_text(self):
        _, _, plain = self.request("GET", "/static/style.css")
        status, headers, raw = self.request(
            "GET", "/static/style.css",
            headers={"Accept-Encoding": "gzip"})
        self.assertEqual(status, 200)
        self.assertEqual(headers.get("Content-Encoding"), "gzip")
        self.assertEqual(gzip.decompress(raw), plain)
        self.assertIn("max-age=3600", headers.get("Cache-Control", ""))

    def test_etag_304(self):
        status, headers, _ = self.request("GET", "/static/app.js")
        self.assertEqual(status, 200)
        etag = headers.get("ETag")
        self.assertTrue(etag)
        self.assertIn("max-age=3600", headers.get("Cache-Control", ""))
        status, headers2, raw = self.request(
            "GET", "/static/app.js", headers={"If-None-Match": etag})
        self.assertEqual(status, 304)
        self.assertEqual(raw, b"")
        self.assertEqual(headers2.get("ETag"), etag)

    # -- slow body must not block health ----------------------------------- #
    def test_slow_body_does_not_block_health(self):
        sock = socket.create_connection(("127.0.0.1", self.port), timeout=10)
        try:
            body = b'{"scenario_id": "case-a", "mode": "shared"}'
            sock.sendall(
                b"POST /api/run HTTP/1.1\r\n"
                b"Host: 127.0.0.1\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: " + str(len(body)).encode() + b"\r\n"
                b"\r\n" + body[:5])  # partial body, then stall
            start = time.monotonic()
            status, _, raw = self.request("GET", "/api/health")
            elapsed = time.monotonic() - start
            self.assertEqual(status, 200)
            self.assertTrue(json.loads(raw)["ok"])
            # Generous bound: health must not wait for the stalled body
            # (socket timeout is 10s; the old lock-held parse blocked ~that).
            self.assertLess(elapsed, 4.0)
        finally:
            sock.close()


class PortParseTests(unittest.TestCase):
    def test_invalid_port_is_friendly_no_traceback(self):
        env = {k: v for k, v in os.environ.items()
               if k not in ("MEKO_API_KEY", "MEKO_DATAPACK_ID")}
        env["PORT"] = "abc"
        proc = subprocess.run([sys.executable, "app.py"], cwd=ROOT, env=env,
                              capture_output=True, text=True, timeout=30)
        self.assertNotEqual(proc.returncode, 0)
        self.assertIn("PORT must be a number", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()

import json
import tempfile
from io import BytesIO
from types import SimpleNamespace
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import Mock
from pathlib import Path

from model import DATA, ROUTER, evaluate
from server import Handler, initialize


class RoutingTests(unittest.TestCase):
    def test_no_overlap(self):
        training = {s.lower() for group in DATA["train"].values() for s in group}
        self.assertTrue(all(s.lower() not in training for _, s in DATA["holdout"]))

    def test_unknown_even_at_zero_threshold(self):
        self.assertEqual(ROUTER.route("purple spaceship", 0)["label"], "Review")

    def test_ambiguity(self):
        self.assertEqual(ROUTER.route("login billing")["reason"], "close scores")

    def test_predicted_queue_and_explanation(self):
        result = ROUTER.route("INVOICE copy")
        self.assertEqual(result["label"], "Billing")
        self.assertIn("invoice", result["ranked"][0]["shared"])

    def test_stricter_cutoff(self):
        a, b = evaluate(0.36), evaluate(0.6)
        self.assertEqual((a["total"], a["routed"], a["correct"], a["exact"]), (16, 11, 11, 15))
        self.assertLess(b["routed"], a["routed"])


class ServiceTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.server = SimpleNamespace(db=Path(tmp.name) / "data.db", server_port=8765)
        initialize(self.server.db)

    def request(self, path, data=None):
        # Feed HTTP bytes into the real handler without needing a listening socket.
        body = json.dumps(data).encode() if data is not None else b""
        method = "POST" if data is not None else "GET"
        request = (f"{method} {path} HTTP/1.1\r\nHost: 127.0.0.1:8765\r\n"
                   f"Content-Type: application/json\r\nContent-Length: {len(body)}\r\n\r\n")
        socket = Mock()
        socket.makefile.return_value = BytesIO(request.encode() + body)
        Handler(socket, ("127.0.0.1", 1234), self.server)
        response = b"".join(bytes(c.args[0]) for c in socket.sendall.call_args_list)
        headers, payload = response.split(b"\r\n\r\n", 1)
        return int(headers.split()[1]), json.loads(payload)

    item = dict(text="reset password", label="Access", version=0)

    def test_evaluation_api(self):
        status, report = self.request("/api/evaluate?threshold=0.60")
        self.assertEqual((status, report["routed"]), (200, 7))

    def test_reject_invalid_inputs(self):
        for path in ["/api/route", "/api/route?text=%20", "/api/evaluate?threshold=nan",
                     "/api/evaluate?threshold=1.2", "/api/route?text=" + "x" * 301]:
            self.assertEqual(self.request(path)[0], 400)
        for invalid in [dict(label="Other"), dict(version=True), dict(text=" ")]:
            self.assertEqual(self.request("/api/decisions", self.item | invalid)[0], 400)

    def test_one_winner_on_concurrent_insert(self):
        def attempt(_):
            return self.request("/api/decisions", self.item)[0]
        with ThreadPoolExecutor(2) as pool:
            self.assertEqual(sorted(pool.map(attempt, range(2))), [200, 409])

    def test_review_does_not_change_classifier(self):
        self.request("/api/decisions", self.item)
        edit = dict(self.item, label="Review", version=1)
        self.assertEqual(self.request("/api/decisions", edit)[0], 200)
        self.assertEqual(self.request("/api/decisions", edit)[0], 409)
        _, route = self.request("/api/route?text=reset%20password")
        self.assertEqual(route["label"], "Access")
        self.assertEqual(route["decision"], dict(edit, version=2))

    def test_database_file_is_not_served(self):
        self.assertEqual(self.request("/reviews.sqlite3")[0], 404)

# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
"""Bounded public Q&A API contract tests; no external provider calls."""
import json
import os
import tempfile
import threading
import unittest
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from runtime.public_qa import server


class PublicQAContractTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        for path, _, _ in server.SOURCE_FILES:
            p = self.root / path
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(
                "QIK-VRT repository evidence and authority. EFFECT_ACK requires observed effect.\n",
                encoding="utf-8")
        (self.root / "docs/fragen").mkdir(parents=True, exist_ok=True)
        (self.root / "docs/fragen/index.html").write_text("TEST_PAGE", encoding="utf-8")
        for static in ("runtime/public_qa/index.html", "docs/news/index.html", "docs/publications/index.html"):
            p = self.root / static
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text("STATIC_PAGE_" + static, encoding="utf-8")
        self.root_patch = patch.object(server, "ROOT", self.root)
        self.root_patch.start()
        self.rate_patch = patch.dict(server.REQUEST_TIMES, {}, clear=True)
        self.rate_patch.start()
        self.httpd = server.LimitedHTTPServer(("127.0.0.1", 0), server.QAHandler)
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.thread.start()
        self.url = "http://127.0.0.1:" + str(self.httpd.server_address[1])

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        self.thread.join(timeout=2)
        self.rate_patch.stop()
        self.root_patch.stop()
        self.tmp.cleanup()

    def post(self, payload, origin="http://localhost:8080", content_type="application/json"):
        req = Request(
            self.url + "/api/ask", data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": content_type, "Origin": origin}, method="POST")
        try:
            with urlopen(req, timeout=2) as res:
                return res.status, json.load(res), res.headers
        except HTTPError as exc:
            return exc.code, json.load(exc), exc.headers

    def test_health_does_not_claim_effect_ack(self):
        with urlopen(self.url + "/api/health") as res:
            data = json.load(res)
        self.assertEqual(data["status"], "up")
        self.assertFalse(data["publication_effect"])
        self.assertFalse(data["source_revision_verified"])

    def test_publisher_and_newsroom_routes_are_read_only(self):
        for route in ("/", "/news/", "/publications/", "/fragen/"):
            with urlopen(self.url + route) as res:
                self.assertEqual(res.status, 200)
                self.assertEqual(res.headers["Cache-Control"], "no-store")

    def test_retrieval_has_hash_and_citation(self):
        with patch.dict(os.environ, {"QIKVRT_QA_PROVIDER": "none"}, clear=False):
            code, data, headers = self.post({"question": "Wie funktioniert QIK-VRT authority?"})
        self.assertEqual(code, 200)
        self.assertEqual(data["status"], "EVIDENCE_ONLY")
        self.assertTrue(data["sources"])
        self.assertEqual(len(data["sources"][0]["sha256"]), 64)
        self.assertIn(data["sources"][0]["revision_kind"], ("MUTABLE_MAIN", "DECLARED_COMMIT_NOT_ATTESTED"))
        self.assertFalse(data["effect_ack_done"])
        self.assertEqual(headers["Cache-Control"], "no-store")

    def test_short_qikvrt_question_finds_sources(self):
        self.assertIn("qikvrt", server.tokens("Was ist QIK-VRT?"))
        self.assertIn("qikvrt", server.tokens("Was ist QIK VRT?"))
        code, data, _ = self.post({"question": "Was ist QIK-VRT?"})
        self.assertEqual(code, 200)
        self.assertEqual(data["status"], "EVIDENCE_ONLY")
        self.assertTrue(data["sources"])
        self.assertFalse(data["independently_verified"])

    def test_unrelated_question_abstains(self):
        code, data, _ = self.post({"question": "Was ist der Durchmesser von Jupiter?"})
        self.assertEqual(code, 200)
        self.assertEqual(data["status"], "NOT_ENOUGH_EVIDENCE")

    def test_origin_rejected(self):
        code, data, _ = self.post({"question": "QIK-VRT"}, origin="https://attacker.example")
        self.assertEqual(code, 403)
        self.assertEqual(data["status"], "ORIGIN_NOT_AUTHORIZED")

    def test_invalid_question_rejected(self):
        code, data, _ = self.post({"question": "x" * 2001})
        self.assertEqual(code, 422)
        self.assertEqual(data["status"], "INVALID_QUESTION")

    def test_rate_limit(self):
        for _ in range(6):
            self.assertEqual(self.post({"question": "QIK-VRT"})[0], 200)
        self.assertEqual(self.post({"question": "QIK-VRT"})[0], 429)

    def test_no_inference_without_explicit_enablement_and_pin(self):
        with patch.dict(os.environ, {
            "QIKVRT_QA_PROVIDER": "anthropic", "QIKVRT_QA_MODEL": "test",
            "QIKVRT_ANTHROPIC_API_KEY": "fake", "QIKVRT_QA_ENABLED": "false"
        }):
            self.assertFalse(server.inference_ready())

    def test_provider_failure_does_not_leak_secret(self):
        with patch.dict(os.environ, {
            "QIKVRT_QA_PROVIDER": "anthropic", "QIKVRT_QA_MODEL": "test",
            "QIKVRT_ANTHROPIC_API_KEY": "secret-not-to-disclose",
            "QIKVRT_QA_ENABLED": "true"
        }), patch.object(server, "SOURCE_COMMIT", "a" * 40), patch.object(
            server, "generate_draft", side_effect=RuntimeError("secret-not-to-disclose")
        ):
            code, data, _ = self.post({"question": "QIK-VRT authority"})
        self.assertEqual(code, 200)
        self.assertEqual(data["status"], "CONTINUE_PROVIDER_UNAVAILABLE")
        self.assertNotIn("secret-not-to-disclose", json.dumps(data))



def sample_release(subject):
    from hashlib import sha256
    import time
    issued = int(time.time()) - 1
    sources = []
    for channel, stance, excerpt in (("REGULAR_WEB", "SUPPORT", "synthetic excerpt A"),
                                     ("DARK_WEB", "DISPUTE", "synthetic excerpt B")):
        sources.append(dict(channel=channel, stance=stance, observed=issued,
                            origin_sha256=sha256(channel.encode()).hexdigest(),
                            excerpt=excerpt, excerpt_sha256=sha256(excerpt.encode()).hexdigest()))
    return dict(schema="qikvrt-wise-web/1", issued=issued, expires=issued + 300, subject=subject,
                checks=dict(rights=True, license=True, security=True, privacy=True,
                            provenance=True, public_release=True),
                claims=[dict(claim="Versuchsbrücke geöffnet", sources=sources)])


class WiseWebTests(unittest.TestCase):
    def setUp(self):
        self.subject = dict(repository="ingolf-lohmann/qik-vrt", head="1"*40, tree="2"*40,
                            version=8, state_sha256="3"*64, receipt_sha256="4"*64)
        self.release = sample_release(self.subject)

    def project(self):
        raw = server.wise_web.encode(self.release)
        return server.wise_web.project(raw, server.sha256(raw).hexdigest(), self.subject)

    def test_all_checks_are_mandatory_even_with_matching_digest(self):
        for check in self.release["checks"]:
            for bad in (False, 1, "true", None):
                with self.subTest(check=check, bad=bad), self.assertRaises(ValueError):
                    self.release["checks"][check] = bad
                    self.project()
            self.release["checks"][check] = True

    def test_each_claim_needs_two_distinct_channels_and_sources(self):
        for key in ("channel", "origin_sha256", "excerpt_sha256", "observed", "stance", "url"):
            self.release = sample_release(self.subject)
            first, second = self.release["claims"][0]["sources"]
            second[key] = {"observed": self.release["issued"]+1, "stance": "TRUE"}.get(key, first.get(key))
            if key == "excerpt_sha256":
                second["excerpt"] = first["excerpt"]
            with self.subTest(key=key), self.assertRaises(ValueError):
                self.project()

    def test_split_conflict_is_rejected(self):
        import copy
        other = copy.deepcopy(self.release["claims"][0])
        other["claim"] = other["claim"].upper()
        self.release["claims"].append(other)
        with self.assertRaises(ValueError):
            self.project()

    def test_tampering_and_stale_review_hold(self):
        raw = server.wise_web.encode(self.release)
        self.release["claims"][0]["sources"][0]["excerpt"] = "altered"
        with self.assertRaises(ValueError):
            self.project()
        with self.assertRaises(ValueError):
            server.wise_web.project(raw, "0"*64, self.subject)
        with self.assertRaises(ValueError):
            server.wise_web.project(raw, server.sha256(raw).hexdigest(), dict(self.subject, version=9))
        for value in (raw + b" ", b'{"claims":[],' + raw[1:]):
            with self.assertRaises(ValueError):
                server.wise_web.pinned(value, server.sha256(value).hexdigest())

    def test_http_comparison_and_revocation(self):
        with tempfile.TemporaryDirectory() as temp:
            graph = self.project()
            folder = Path(temp)
            current = folder / "current.json"
            current.write_bytes(server.wise_web.encode(self.subject))
            (folder / "projection.json").write_bytes(graph)
            env = dict(QIKVRT_WISE_WEB_DIR=temp, QIKVRT_WISE_WEB_SHA256=server.sha256(graph).hexdigest(),
                       QIKVRT_SOURCE_TREE=self.subject["tree"])
            httpd = server.LimitedHTTPServer(("127.0.0.1", 0), server.QAHandler)
            self.addCleanup(httpd.server_close)
            worker = threading.Thread(target=httpd.serve_forever, daemon=True)
            worker.start()
            self.addCleanup(worker.join, 2)
            self.addCleanup(httpd.shutdown)

            def ask(value):
                req = Request("http://127.0.0.1:%s/api/wise-web" % httpd.server_port,
                              data=json.dumps(value).encode(), headers={"Content-Type": "application/json",
                              "Origin": "http://localhost:8080"})
                with urlopen(req, timeout=2) as res:
                    return json.load(res)

            question = {"question": "Ist die Versuchsbrücke offen?"}
            with patch.dict(os.environ, env), patch.object(server, "SOURCE_COMMIT", self.subject["head"]), \
                    patch.object(server, "answer_question", side_effect=AssertionError("model path")), \
                    patch.dict(server.REQUEST_TIMES, {}, clear=True):
                out = ask(question)
                self.assertEqual(out["claims"][0]["assessment"], "CONFLICT")
                self.assertNotIn("synthetic excerpt", json.dumps(out))
                self.assertFalse(out["effect_ack_done"] or out["independently_verified"])
                self.assertEqual(ask({"question": "Jupiter"})["status"], "NOT_ENOUGH_EVIDENCE")
                with self.assertRaises(HTTPError) as err:
                    ask(dict(question, checks={"rights": True}))
                self.assertEqual(err.exception.code, 400)
                current.write_bytes(server.wise_web.encode(dict(self.subject, version=9)))
                self.assertEqual(ask(question)["status"], "HOLD_WISE_WEB")
                current.unlink()
                self.assertEqual(ask(question)["claims"], [])

    def test_unanimous_dispute_is_not_reported_as_agreement(self):
        expected = {("SUPPORT", "SUPPORT"): "CONCORDANT", ("DISPUTE", "DISPUTE"): "DISPUTED",
                    ("SUPPORT", "DISPUTE"): "CONFLICT", ("DISPUTE", "UNCERTAIN"): "UNCERTAIN"}
        script = (server.ROOT / "docs/assets/js/qikvrt-questions.js").read_text(encoding="utf-8")
        for stances, assessment in expected.items():
            for source, stance in zip(self.release["claims"][0]["sources"], stances):
                source["stance"] = stance
            graph = self.project()
            with self.subTest(stances=stances), tempfile.TemporaryDirectory() as temp:
                Path(temp, "projection.json").write_bytes(graph)
                Path(temp, "current.json").write_bytes(server.wise_web.encode(self.subject))
                with patch.dict(os.environ, QIKVRT_WISE_WEB_DIR=temp, QIKVRT_SOURCE_TREE=self.subject["tree"],
                                QIKVRT_WISE_WEB_SHA256=server.sha256(graph).hexdigest()):
                    out = server.wise_web.query("Versuchsbrücke", server.tokens, self.subject["head"])
                self.assertEqual(out["claims"][0]["assessment"], assessment)
                self.assertIn(assessment + ": \"", script)

    def test_subject_time_and_byte_boundaries(self):
        graph = self.project()
        with tempfile.TemporaryDirectory() as temp:
            env = dict(QIKVRT_WISE_WEB_DIR=temp, QIKVRT_WISE_WEB_SHA256=server.sha256(graph).hexdigest(),
                       QIKVRT_SOURCE_TREE=self.subject["tree"])
            folder = Path(temp)
            (folder / "current.json").write_bytes(server.wise_web.encode(self.subject))
            path = folder / "projection.json"
            path.write_bytes(graph)

            def status(head=self.subject["head"]):
                return server.wise_web.query("Versuchsbrücke", server.tokens, head)["status"]

            with patch.dict(os.environ, env):
                self.assertEqual(status(), "EVIDENCE_ONLY")
                self.assertEqual(status("main"), "HOLD_WISE_WEB")
                with patch.dict(os.environ, QIKVRT_SOURCE_TREE="f"*40):
                    self.assertEqual(status(), "HOLD_WISE_WEB")
                for now in (self.release["issued"]-1, self.release["expires"]):
                    with patch.object(server.wise_web.time, "time", return_value=now):
                        self.assertEqual(status(), "HOLD_WISE_WEB")
                for denied in (graph+b" ", b"{" * 270000, b"{}"):
                    path.write_bytes(denied)
                    self.assertEqual(status(), "HOLD_WISE_WEB")


if __name__ == "__main__":
    unittest.main()

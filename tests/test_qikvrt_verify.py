# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Copyright 2026 Ingolf Lohmann.
"""Offline qualification of the self-verifying prover.
python3 -B -m unittest tests.test_qikvrt_verify
"""
import pathlib
import sys
import unittest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))

from tools.qikvrt_verify import online_verify, self_verify, suggest  # noqa: E402

TAG = {"tag": "v1", "commit": "a" * 40, "tree": "b" * 40}


def fetch_ok(url):
    if "git/ref/tags/" in url:
        return {"object": {"type": "commit", "sha": "a" * 40}}
    if "git/commits/" in url:
        return {"tree": {"sha": "b" * 40}}
    if "zenodo.org/api/records/" in url:
        rid = url.rsplit("/", 1)[-1]
        return {"doi": f"10.5281/zenodo.{rid}"}
    raise AssertionError(url)


class Online(unittest.TestCase):
    def test_matching_refs_pass(self):
        r = online_verify(fetch_ok, tags=[TAG], dois=["10.5281/zenodo.123"], ietf=[])
        self.assertTrue(r[0]["ok"])              # github tag matches
        self.assertTrue(r[1]["ok"])              # zenodo record present
        self.assertIsNone(r[-1]["ok"])           # ietf not pinned -> SKIP

    def test_mismatch_is_fail_not_skip(self):
        bad = {"tag": "v1", "commit": "c" * 40, "tree": "d" * 40}
        r = online_verify(fetch_ok, tags=[bad], dois=[], ietf=[])
        self.assertFalse(r[0]["ok"])

    def test_unreachable_is_none_not_fail(self):
        def boom(url):
            raise OSError("no net")
        r = online_verify(boom, tags=[TAG], dois=[], ietf=[])
        self.assertIsNone(r[0]["ok"])


class SelfAndSuggest(unittest.TestCase):
    def test_self_verify_runs_and_reports_known_checks(self):
        names = {r["name"] for r in self_verify()}
        self.assertEqual(names, {"integrity", "watermark", "license"})

    def test_suggest_points_to_regeneration_on_integrity_failure(self):
        tips = suggest([{"name": "integrity", "ok": False, "detail": ""}], [])
        self.assertTrue(any("qikvrt_integrity.py generate" in t for t in tips))

    def test_suggest_offers_online_when_self_holds(self):
        tips = suggest([{"name": "integrity", "ok": True, "detail": ""},
                        {"name": "watermark", "ok": True, "detail": ""},
                        {"name": "license", "ok": True, "detail": ""}], [])
        self.assertTrue(any("online" in t for t in tips))


if __name__ == "__main__":
    unittest.main()

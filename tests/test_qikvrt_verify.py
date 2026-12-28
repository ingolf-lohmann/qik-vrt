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


class NativeRuntime(unittest.TestCase):
    def test_matching_native_seed_passes(self):
        from tools.qikvrt_verify import native_verify
        def run_ok(target, root):
            return True, "ARCH=%s\nWATERMARK_SEED_6BIT=18\n" % (target["arch"] or "NON_M68K")
        r = native_verify(run_ok, targets=[{"name": "megast-m68k", "cc": ["x"], "run": ["y"], "arch": "MC68000_FAMILY"}])
        self.assertTrue(r[0]["ok"])
        self.assertEqual(r[0]["name"], "run:megast-m68k")

    def test_wrong_native_seed_fails(self):
        from tools.qikvrt_verify import native_verify
        def run_bad(target, root):
            return True, "ARCH=MC68000_FAMILY\nWATERMARK_SEED_6BIT=7\n"
        r = native_verify(run_bad, targets=[{"name": "megast-m68k", "cc": ["x"], "run": ["y"], "arch": "MC68000_FAMILY"}])
        self.assertFalse(r[0]["ok"])

    def test_suggest_notes_absent_toolchain(self):
        from tools.qikvrt_verify import suggest
        tips = suggest([], [{"name": "run:powerpc", "ok": None, "detail": "toolchain absent"}])
        self.assertTrue(any("toolchain absent" in t for t in tips))


class SkipIsNotPass(unittest.TestCase):
    def test_megast_with_absent_toolchain_is_incomplete_not_pass(self):
        import tools.qikvrt_verify as V
        orig = V._toolchain_present
        V._toolchain_present = lambda t: False       # simulate the Owner's environment (no cross toolchain)
        try:
            code = V.main(["megast", "--no-color"])
        finally:
            V._toolchain_present = orig
        self.assertEqual(code, 2)                    # INCOMPLETE, non-zero -- never a false PASS


class Installer(unittest.TestCase):
    def test_detect_platform_reports_core_fields(self):
        from tools.qikvrt_verify import detect_platform
        p = detect_platform()
        self.assertIn("system", p); self.assertIn("machine", p); self.assertIn("pkg_manager", p)

    def test_plan_on_apt_proposes_sudo_apt_for_missing(self):
        from tools.qikvrt_verify import provision_plan, COMPONENTS
        import tools.qikvrt_verify as V, shutil
        orig = shutil.which
        V.shutil.which = lambda b: None            # pretend nothing is installed
        try:
            plan = provision_plan("megast-full", {"system": "Linux", "pkg_manager": "apt-get"})
        finally:
            V.shutil.which = orig
        self.assertEqual(plan[0]["component"], "hatari")
        self.assertFalse(plan[0]["present"])
        self.assertTrue(plan[0]["install"].startswith("sudo apt-get install -y hatari"))

    def test_plan_without_pkg_manager_falls_back_to_manual(self):
        from tools.qikvrt_verify import provision_plan
        import tools.qikvrt_verify as V, shutil
        orig = shutil.which
        V.shutil.which = lambda b: None
        try:
            plan = provision_plan("native", {"system": "SunOS", "pkg_manager": None})
        finally:
            V.shutil.which = orig
        self.assertTrue(any(r["install"].startswith("manual:") for r in plan))


class UniversalProvide(unittest.TestCase):
    def test_unknown_target_is_reported(self):
        from tools.qikvrt_verify import provide
        import pathlib, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = provide("no-such-target", pathlib.Path(d))
        self.assertFalse(r["ok"]); self.assertIn("unknown", r["detail"])

    def test_macos_target_is_honest_sdk_gap(self):
        from tools.qikvrt_verify import provide
        import pathlib, tempfile
        with tempfile.TemporaryDirectory() as d:
            r = provide("macos-x86_64", pathlib.Path(d))
        self.assertIsNone(r["ok"]); self.assertIn("SDK", r["detail"])

    def test_registry_covers_linux_and_megast_bases(self):
        from tools.qikvrt_verify import BUILD_TARGETS
        for t in ("linux-x86_64", "megast-m68k", "windows-x86_64", "sparc64"):
            self.assertIn(t, BUILD_TARGETS)

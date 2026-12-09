"""
Tests for the apn_compare step. Fake SVN (test_fetch); the Draftable upload is
replaced, so nothing leaves the machine.
"""

import copy
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from fit_release.config import load_config
from fit_release.runner import Options, run, select_steps
from fit_release.steps import apn_compare
from fit_release.steps.apn_compare import ApnCompareError
from tests.test_config import VALID
from tests.test_fetch import APN_URL, MP_URL, FakeSvn, make_files

BASE_URL = VALID["apn_compare_base"]["svn_link"]


class ApnCompareTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_cmp_")
        self.tmp = Path(self._tmp.name)
        self.addCleanup(self._tmp.cleanup)
        mp = make_files(self.tmp / "svn_mp", [
            "Readme.txt", "Doxygen/", "r01an1819xx0470-rx-dtc-dmac2.zip",
            "FITModules/r_dtc_rx_v4.70/x.c", "FITModules/r_dtc_rx_v4.70.zip"])
        apn = self.tmp / "svn_apn"
        apn.mkdir()
        (apn / "r01an1819ej0470-rx-dtc-dmac2.pdf").write_text("new en")
        (apn / "r01an1819jj0470-rx-dtc-dmac2.pdf").write_text("new ja")
        self.base = self.tmp / "svn_base"
        self.base.mkdir()
        (self.base / "r01an1819ej0460-rx-dtc-dmac2.pdf").write_text("old en")
        (self.base / "r01an1819jj0460-rx-dtc-dmac2.pdf").write_text("old ja")
        (self.base / "r01an1815ej0570-rx-serial.pdf").write_text("other module")
        self.svn = FakeSvn({MP_URL: mp, APN_URL: apn, BASE_URL: self.base})

        data = copy.deepcopy(VALID)
        data["output_dir"] = str(self.tmp / "out")
        (self.tmp / "release.json").write_text(json.dumps(data), encoding="utf-8")
        self.config = load_config(self.tmp / "release.json")
        self.ws = self.tmp / "ws"

        self.calls = []
        patch = mock.patch.object(apn_compare, "compare_on_draftable", self.fake_compare)
        patch.start()
        self.addCleanup(patch.stop)
        for redirect in (redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO())):
            redirect.__enter__()
            self.addCleanup(redirect.__exit__, None, None, None)

    def fake_compare(self, pairs, headless):
        self.calls.append((pairs, headless))
        return {lang: f"https://draftable.example/compare/{lang}" for lang in pairs}

    def compare(self, **options):
        run(self.config, Options(workspace=self.ws, only="fetch"), svn=self.svn)
        run(self.config, Options(workspace=self.ws, only="apn_compare", compare=True, **options),
            svn=self.svn)

    def test_links_saved(self):
        self.compare()
        pairs, headless = self.calls[0]
        self.assertFalse(headless)                              # visible by default
        self.assertEqual({lang: (b.name, n.name) for lang, (b, n) in pairs.items()}, {
            "english": ("r01an1819ej0460-rx-dtc-dmac2.pdf", "r01an1819ej0470-rx-dtc-dmac2.pdf"),
            "japan": ("r01an1819jj0460-rx-dtc-dmac2.pdf", "r01an1819jj0470-rx-dtc-dmac2.pdf")})

        result = json.loads((self.tmp / "out" / "apn_comparison_results.json").read_text())
        self.assertEqual(result["english_comparison_link"], "https://draftable.example/compare/english")
        self.assertEqual(result["japan_comparison_link"], "https://draftable.example/compare/japan")
        report = json.loads((self.tmp / "out" / "run_report.json").read_text())
        en = report["apn_compare"]["comparisons"]["english"]
        self.assertEqual((en["base_revision"], en["new_revision"], en["identical"]), (35333, 36000, False))
        self.assertEqual(report["revisions"]["apn_compare_base"]["revision"], 35287)
        self.assertEqual(report["warnings"], [])
        self.assertIn((BASE_URL, 35287), self.svn.exports)

    def test_headless(self):
        self.compare(compare_headless=True)
        self.assertTrue(self.calls[0][1])

    def test_identical_files_warn(self):
        (self.base / "r01an1819jj0460-rx-dtc-dmac2.pdf").write_text("new ja")
        self.compare()
        report = json.loads((self.tmp / "out" / "run_report.json").read_text())
        self.assertTrue(report["apn_compare"]["comparisons"]["japan"]["identical"])
        self.assertEqual(len(report["warnings"]), 1)

    def test_missing_base_pdf_stops_before_upload(self):
        (self.base / "r01an1819jj0460-rx-dtc-dmac2.pdf").unlink()
        with self.assertRaises(ApnCompareError) as ctx:
            self.compare()
        self.assertIn("japan APN PDF", str(ctx.exception))
        self.assertEqual(self.calls, [])

    def test_two_base_pdfs_stop(self):
        (self.base / "r01an1819ej0450-rx-dtc-dmac2.pdf").write_text("older")
        with self.assertRaises(ApnCompareError) as ctx:
            self.compare()
        self.assertIn("r01an1819ej0450-rx-dtc-dmac2.pdf", str(ctx.exception))

    def test_runs_only_with_compare(self):
        self.assertNotIn("apn_compare", select_steps(Options()))
        self.assertIn("apn_compare", select_steps(Options(compare=True)))


if __name__ == "__main__":
    unittest.main()

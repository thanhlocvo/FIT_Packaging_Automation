"""
Tests for the fetch step with a fake SVN client that exports local folder trees.
"""

import copy
import io
import json
import shutil
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from fit_release.config import LATEST, load_config
from fit_release.runner import Options, run
from fit_release.steps.fetch import FetchError, load_result
from tests.test_config import SVN, VALID

MP_URL = VALID["source_mp"]["svn_link"]
APN_URL = VALID["apn"]["svn_link"]
FITMODULES_URL = f"{SVN}/branches/dtc/FITModules"
DEMOS_URL = f"{SVN}/branches/dtc/FITDemos"


class FakeSvn:
    def __init__(self, trees: dict, latest: int = 36000):
        self.trees, self.latest = trees, latest
        self.exports, self.infos = [], []

    def resolve_revision(self, source):
        return self.latest if source.svn_revision == LATEST else source.svn_revision

    def last_changed_revision(self, url, at_revision=None):
        self.infos.append((url, at_revision))
        return {"FITModules": 35331, "Doxygen": 34325}.get(url.rsplit("/", 1)[-1], 35333)

    def export(self, url, revision, dest):
        self.exports.append((url, revision))
        src = self.trees[url]
        shutil.copytree(src, dest) if src.is_dir() else shutil.copy2(src, dest)
        return dest


def make_files(root: Path, names: list[str]) -> Path:
    for name in names:
        path = root / name
        if name.endswith("/"):
            path.mkdir(parents=True, exist_ok=True)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text("x")
    return root


class FetchTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_fetch_")
        self.tmp = Path(self._tmp.name)
        self.mp = make_files(self.tmp / "svn_mp", [
            "Readme.txt", "Doxygen/xml/index.xml",
            "FITModules/r_dtc_rx_v4.70/r_dtc_rx/doc/en/old.pdf",
            "FITModules/r_dtc_rx_v4.70.zip", "FITModules/r_dtc_rx_v4.70.xml",
            "r01an1819xx0470-rx-dtc-dmac2.zip",
        ])
        self.apn = make_files(self.tmp / "svn_apn", [
            "r01an1819ej0470-rx-dtc-dmac2.pdf", "r01an1819jj0470-rx-dtc-dmac2.pdf",
        ])
        self.trees = {MP_URL: self.mp, APN_URL: self.apn}
        self._out = redirect_stdout(io.StringIO())
        self._err = redirect_stderr(io.StringIO())
        self._out.__enter__()
        self._err.__enter__()

    def tearDown(self):
        self._err.__exit__(None, None, None)
        self._out.__exit__(None, None, None)
        self._tmp.cleanup()

    def config(self, **changes):
        data = copy.deepcopy(VALID)
        data["output_dir"] = str(self.tmp / "out")
        data.update(changes)
        path = self.tmp / "release.json"
        path.write_text(json.dumps(data), encoding="utf-8")
        return load_config(path)

    def fetch(self, config, svn=None):
        ws = self.tmp / "ws"
        svn = svn or FakeSvn(self.trees)
        run(config, Options(only="fetch", workspace=ws), svn=svn)
        return ws, svn

    def fetch_error(self, config, svn=None) -> str:
        with self.assertRaises(FetchError) as ctx:
            self.fetch(config, svn)
        return str(ctx.exception)

    # ---- success ---------------------------------------------------------
    def test_no_update_everywhere(self):
        ws, svn = self.fetch(self.config())
        self.assertEqual(sorted(u for u, _ in svn.exports), sorted([MP_URL, APN_URL]))

        class Ctx:  # load_result only needs work_dir
            work_dir = ws
        res = load_result(Ctx)
        self.assertEqual(res.revisions, {"source_mp": 36000, "apn": 36000})
        self.assertEqual(res.source_mp_name, "20270129_1819_DTC_v4_70")
        self.assertEqual(res.source_demo_zip.name, "r01an1819xx0470-rx-dtc-dmac2.zip")
        self.assertEqual(res.fitmodules_dir, ws / "fetch" / "source_mp" / "FITModules")
        self.assertIsNone(res.demos_dir)
        self.assertEqual(res.doxygen_dir.name, "Doxygen")
        self.assertEqual(res.apn_pdfs["english"].name, "r01an1819ej0470-rx-dtc-dmac2.pdf")
        self.assertEqual(res.module_version, "4.70")
        for path in (res.source_demo_zip, res.fitmodules_dir, res.doxygen_dir, *res.apn_pdfs.values()):
            self.assertTrue(path.exists(), path)

        # Readme: no_update links are derived from source_mp, revision per sub path
        self.assertEqual(res.readme_sources["FITModule"],
                         {"svn_link": f"{MP_URL}/FITModules", "revision": 35331})
        self.assertEqual(res.readme_sources["Demos"],
                         {"svn_link": f"{MP_URL}/r01an1819xx0470-rx-dtc-dmac2.zip", "revision": 35333})
        self.assertEqual(res.readme_sources["Doxygen"]["revision"], 34325)
        self.assertEqual(res.readme_sources["APN"], {"svn_link": APN_URL, "revision": 36000})
        self.assertTrue(all(at == 36000 for _, at in svn.infos))  # pinned to source_mp revision

        report = json.loads((self.tmp / "out" / "run_report.json").read_text())
        self.assertEqual(report["revisions"]["apn"]["revision"], 36000)
        self.assertEqual(report["revisions"]["source_mp"]["configured"], LATEST)

    def test_linked_fitmodules_and_demos(self):
        self.trees[FITMODULES_URL] = make_files(self.tmp / "svn_fit", [
            "r_dtc_rx_v4.70/r_dtc_rx/doc/en/x.pdf", "r_dtc_rx_v4.70.zip"])
        self.trees[DEMOS_URL] = make_files(self.tmp / "svn_demos", ["dtc_demo_rskrx130.zip"])
        cfg = self.config(fitmodules={"svn_link": FITMODULES_URL, "svn_revision": 35999},
                          demos={"svn_link": DEMOS_URL, "svn_revision": "latest"})
        ws, svn = self.fetch(cfg)

        class Ctx:
            work_dir = ws
        res = load_result(Ctx)
        self.assertEqual(res.fitmodules_dir, ws / "fetch" / "fitmodules")
        self.assertEqual(res.demos_dir, ws / "fetch" / "demos")
        self.assertEqual(res.revisions["fitmodules"], 35999)
        self.assertEqual(res.readme_sources["FITModule"], {"svn_link": FITMODULES_URL, "revision": 35999})
        self.assertEqual(res.readme_sources["Demos"], {"svn_link": DEMOS_URL, "revision": 36000})
        self.assertEqual([u for u, _ in svn.infos], [f"{MP_URL}/Doxygen"])  # only no_update needs info

    # ---- checks ----------------------------------------------------------
    def test_fitmodules_link_with_wrong_version_stops(self):
        self.trees[FITMODULES_URL] = make_files(self.tmp / "svn_fit", [
            "r_dtc_rx_v4.60/", "r_dtc_rx_v4.60.zip"])
        msg = self.fetch_error(self.config(fitmodules={"svn_link": FITMODULES_URL, "svn_revision": 1}))
        self.assertIn("module.version is 4.70", msg)
        self.assertIn("r_dtc_rx_v4.60.zip", msg)
        self.assertIn("point it to the 4.70 module", msg)

    def test_source_fitmodules_with_wrong_version_stops(self):
        # folder name says 4.70 but the files inside are 4.60
        (self.mp / "FITModules" / "r_dtc_rx_v4.70.zip").rename(self.mp / "FITModules" / "r_dtc_rx_v4.60.zip")
        msg = self.fetch_error(self.config())
        self.assertIn("no_update", msg)
        self.assertIn("set module.version back to 4.60", msg)

    def test_module_folder_missing(self):
        shutil.rmtree(self.mp / "FITModules" / "r_dtc_rx_v4.70")
        self.assertIn("no r_dtc_rx_v4.70 folder", self.fetch_error(self.config()))

    def test_apn_pdf_of_other_version_stops(self):
        (self.apn / "r01an1819ej0470-rx-dtc-dmac2.pdf").rename(self.apn / "r01an1819ej0460-rx-dtc-dmac2.pdf")
        msg = self.fetch_error(self.config())
        self.assertIn("english APN PDF", msg)
        self.assertIn("r01an1819ej0460-rx-dtc-dmac2.pdf", msg)  # shows what is there

    def test_two_demo_zips_stop(self):
        make_files(self.mp, ["r01an1819xx0460-rx-dtc-dmac2.zip"])
        self.assertIn("exactly one demo zip", self.fetch_error(self.config()))

    def test_missing_readme_or_doxygen(self):
        (self.mp / "Readme.txt").unlink()
        self.assertIn("no Readme.txt", self.fetch_error(self.config()))
        (self.mp / "Readme.txt").write_text("x")
        shutil.rmtree(self.tmp / "ws")
        shutil.rmtree(self.mp / "Doxygen")
        self.assertIn("no Doxygen folder", self.fetch_error(self.config()))

    def test_empty_demos_link(self):
        self.trees[DEMOS_URL] = make_files(self.tmp / "svn_demos", ["./"])
        msg = self.fetch_error(self.config(demos={"svn_link": DEMOS_URL, "svn_revision": 1}))
        self.assertIn("empty folder", msg)

    def test_load_result_without_fetch(self):
        class Ctx:
            work_dir = self.tmp / "nothing"
        with self.assertRaises(FetchError):
            load_result(Ctx)


if __name__ == "__main__":
    unittest.main()

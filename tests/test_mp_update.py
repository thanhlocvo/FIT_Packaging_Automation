"""
Tests for the mp_update step: fetch -> fitmodules_apn -> zip_package -> mp_update
with a fake SVN (test_fetch) and the online SBOM validation replaced.
"""

import copy
import io
import json
import shutil
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from fit_release.config import load_config
from fit_release.runner import Options, run
from fit_release.steps import zip_package
from fit_release.steps.mp_update import MpUpdateError, update_readme_text
from tests.test_config import SVN, VALID
from tests.test_fetch import APN_URL, FakeSvn, make_files
from tests.test_zip_package import SBOM_JSON, SBOM_SPDX, make_demo_zip

MP_PARENT = f"{SVN}/trunk/FITModules_MP"
DOXYGEN_URL = f"{SVN}/branches/dtc/Doxygen"
FITMODULES_URL = f"{SVN}/branches/dtc/FITModules"
PEER = VALID["peer_review_link"]

README = (
    "This package obtained from:\r\n\r\n"
    "SVN:\r\n{mp}/FITModules\r\nRevision: 1\r\n\r\n"
    "APN:\r\nhttps://old/apn\r\nRevision: 2\r\n\r\n"
    "Demos:\r\n{mp}/{zip}\r\nRevision: 3\r\n\r\n"
    "Doxygen:\r\n{mp}/Doxygen\r\nRevision: 4\r\n\r\n"
    "Link to Peer Review for MP Package:\r\nhttps://old/review"   # no newline at the end
)


def make_source_mp(root: Path, folder: str, version: str) -> Path:
    """A FITModules_MP folder with module <version> and a demo zip of that version."""
    code = version.replace(".", "").zfill(4)
    top = f"r01an1819xx{code}-rx-dtc-dmac2"
    module = f"FITModules/r_dtc_rx_v{version}"
    mp = make_files(root, [
        "Doxygen/html/index.html",
        f"{module}/r_dtc_rx/src/r_dtc_rx.c",
        f"{module}/r_dtc_rx/doc/en/r01an1819ej{code}-rx-dtc-dmac2.pdf",
        f"{module}/r_dtc_rx/doc/ja/r01an1819jj{code}-rx-dtc-dmac2.pdf",
        f"FITModules/r_dtc_rx_v{version}.zip", f"FITModules/r_dtc_rx_v{version}.xml",
    ])
    (mp / "Readme.txt").write_bytes(README.format(mp=f"{MP_PARENT}/{folder}", zip=f"{top}.zip").encode())
    make_demo_zip(mp / f"{top}.zip", top, {
        "FITDemos/": "", "FITDemos/demo.zip": "demo", "FITModules/": "",
        f"FITModules/r_dtc_rx_v{version}.zip": "old",
        f"r01an1819ej{code}-rx-dtc-dmac2.pdf": "en", f"r01an1819jj{code}-rx-dtc-dmac2.pdf": "ja",
        f"r_dtc_rx_v{version}_sbom.json": SBOM_JSON, f"r_dtc_rx_v{version}_sbom.spdx": SBOM_SPDX,
    })
    return mp


class ReadmeTextTests(unittest.TestCase):
    SOURCES = {s: {"svn_link": f"https://new/{s}", "revision": n}
               for n, s in enumerate(("FITModule", "APN", "Demos", "Doxygen"), start=10)}

    def setUp(self):
        self._out = redirect_stdout(io.StringIO())
        self._out.__enter__()
        self.addCleanup(self._out.__exit__, None, None, None)

    def test_lines_and_endings(self):
        text = README.format(mp="https://mp", zip="a.zip")
        new, changes = update_readme_text(text, self.SOURCES, "https://new/review")
        self.assertEqual(new, (
            "This package obtained from:\r\n\r\n"
            "FITModules:\r\nhttps://new/FITModule\r\nRevision: 10\r\n\r\n"
            "APN:\r\nhttps://new/APN\r\nRevision: 11\r\n\r\n"
            "Demos:\r\nhttps://new/Demos\r\nRevision: 12\r\n\r\n"
            "Doxygen:\r\nhttps://new/Doxygen\r\nRevision: 13\r\n\r\n"
            "Link to Peer Review for MP Package:\r\nhttps://new/review"))
        self.assertEqual(len(changes), 10)   # 9 values + "SVN:" -> "FITModules:"

    def test_lf_and_final_newline_kept(self):
        text = README.format(mp="https://mp", zip="a.zip").replace("\r\n", "\n") + "\n"
        new, _ = update_readme_text(text, self.SOURCES, PEER)
        self.assertNotIn("\r", new)
        self.assertTrue(new.endswith(PEER + "\n"))

    def test_missing_revision_line_stops(self):
        text = README.format(mp="https://mp", zip="a.zip").replace("Revision: 3", "Rev 3")
        with self.assertRaises(MpUpdateError) as ctx:
            update_readme_text(text, self.SOURCES, PEER)
        self.assertIn("'Demos:'", str(ctx.exception))

    def test_missing_header_stops(self):
        text = README.format(mp="https://mp", zip="a.zip").replace("Doxygen:", "Docs:")
        with self.assertRaises(MpUpdateError) as ctx:
            update_readme_text(text, self.SOURCES, PEER)
        self.assertIn("'Doxygen:'", str(ctx.exception))

    def test_new_header_format(self):
        # RIIC v3.12 Readme: "FITModules:" instead of "SVN:", "Doxygen" without ":"
        text = (README.format(mp="https://mp", zip="a.zip")
                .replace("SVN:", "FITModules:").replace("Doxygen:", "Doxygen"))
        new, changes = update_readme_text(text, self.SOURCES, PEER)
        self.assertIn("FITModules:\r\nhttps://new/FITModule\r\nRevision: 10\r\n", new)
        self.assertIn("Doxygen:\r\nhttps://new/Doxygen\r\nRevision: 13\r\n", new)
        self.assertIn({"old": "Doxygen", "new": "Doxygen:"}, changes)
        self.assertNotIn("SVN:", new)

    def test_old_and_new_header_together_stops(self):
        text = README.format(mp="https://mp", zip="a.zip").replace(
            "APN:", "FITModules:\r\nhttps://x\r\nRevision: 9\r\n\r\nAPN:")
        with self.assertRaises(MpUpdateError) as ctx:
            update_readme_text(text, self.SOURCES, PEER)
        self.assertIn("found 2", str(ctx.exception))


class MpUpdateTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_mp_")
        self.tmp = Path(self._tmp.name)
        self.apn = make_files(self.tmp / "svn_apn", [
            "r01an1819ej0480-rx-dtc-dmac2.pdf", "r01an1819jj0480-rx-dtc-dmac2.pdf",
            "r01an1819ej0470-rx-dtc-dmac2.pdf", "r01an1819jj0470-rx-dtc-dmac2.pdf"])
        self.trees = {APN_URL: self.apn}
        self.ws = self.tmp / "ws"
        patch = mock.patch.object(zip_package, "validate_sbom_files", lambda *args: None)
        patch.start()
        self.addCleanup(patch.stop)
        self._out = redirect_stdout(io.StringIO())
        self._err = redirect_stderr(io.StringIO())
        self._out.__enter__()
        self._err.__enter__()

    def tearDown(self):
        self._err.__exit__(None, None, None)
        self._out.__exit__(None, None, None)
        self._tmp.cleanup()

    def build(self, source_folder="20270129_1819_DTC_v4_70", source_version="4.70", **changes):
        url = f"{MP_PARENT}/{source_folder}"
        self.trees[url] = make_source_mp(self.tmp / "svn" / source_folder, source_folder, source_version)
        data = copy.deepcopy(VALID)
        data["source_mp"] = {"svn_link": url, "svn_revision": "latest"}
        data["output_dir"] = str(self.tmp / "out")
        for key, value in changes.items():
            if key == "module":
                data["module"].update(value)
            else:
                data[key] = value
        (self.tmp / "release.json").write_text(json.dumps(data), encoding="utf-8")
        config = load_config(self.tmp / "release.json")
        svn = FakeSvn(self.trees)
        for step in ("fetch", "fitmodules_apn", "zip_package", "mp_update"):
            run(config, Options(workspace=self.ws, only=step), svn=svn)
        return url

    def readme(self, folder: str) -> str:
        return (self.tmp / "out" / folder / "Readme.txt").read_bytes().decode()

    def test_same_version_no_update(self):
        url = self.build()
        out = self.tmp / "out" / "20270129_1819_DTC_v4_70"
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["Doxygen", "FITModules", "Readme.txt", "r01an1819xx0470-rx-dtc-dmac2.zip"])
        # FITModules = fitmodules_apn output (new APN PDF inside the module folder)
        self.assertTrue((out / "FITModules/r_dtc_rx_v4.70/r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf").is_file())
        built = self.ws / "fitmodules_apn/FITModules/r_dtc_rx_v4.70.zip"
        self.assertEqual((out / "FITModules/r_dtc_rx_v4.70.zip").read_bytes(), built.read_bytes())
        # demo zip = zip_package output
        self.assertEqual((out / "r01an1819xx0470-rx-dtc-dmac2.zip").read_bytes(),
                         (self.ws / "zip_package/r01an1819xx0470-rx-dtc-dmac2.zip").read_bytes())
        # Readme per §3.3: no_update links derived from source_mp, FakeSvn revisions
        self.assertEqual(self.readme(out.name), (
            "This package obtained from:\r\n\r\n"
            f"FITModules:\r\n{url}/FITModules\r\nRevision: 35331\r\n\r\n"
            f"APN:\r\n{APN_URL}\r\nRevision: 36000\r\n\r\n"
            f"Demos:\r\n{url}/r01an1819xx0470-rx-dtc-dmac2.zip\r\nRevision: 35333\r\n\r\n"
            f"Doxygen:\r\n{url}/Doxygen\r\nRevision: 34325\r\n\r\n"
            f"Link to Peer Review for MP Package:\r\n{PEER}"))
        # the source export is not changed
        self.assertIn("Revision: 1\r\n", (self.ws / "fetch/source_mp/Readme.txt").read_text(newline=""))
        report = json.loads((self.tmp / "out" / "run_report.json").read_text())
        self.assertEqual(report["mp_update"]["mp_folder"], out.name)

    def test_new_version_with_links(self):
        # 4.70 -> 4.80: new FITModules and Doxygen from links, new date
        self.trees[FITMODULES_URL] = make_files(self.tmp / "svn_fit", [
            "r_dtc_rx_v4.80/r_dtc_rx/src/r_dtc_rx.c",
            "r_dtc_rx_v4.80/r_dtc_rx/doc/en/old.pdf", "r_dtc_rx_v4.80/r_dtc_rx/doc/ja/old.pdf",
            "r_dtc_rx_v4.80.zip", "r_dtc_rx_v4.80.xml"])
        self.trees[DOXYGEN_URL] = make_files(self.tmp / "svn_dox", ["html/new.html"])
        url = self.build(module={"version": "4.80", "release_date": "20270630"},
                         fitmodules={"svn_link": FITMODULES_URL, "svn_revision": 36100},
                         doxygen={"svn_link": DOXYGEN_URL, "svn_revision": 36200})
        out = self.tmp / "out" / "20270630_1819_DTC_v4_80"
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["Doxygen", "FITModules", "Readme.txt", "r01an1819xx0480-rx-dtc-dmac2.zip"])
        self.assertEqual(sorted(p.name for p in (out / "FITModules").iterdir()),
                         ["r_dtc_rx_v4.80", "r_dtc_rx_v4.80.xml", "r_dtc_rx_v4.80.zip"])
        self.assertEqual([p.name for p in (out / "Doxygen/html").iterdir()], ["new.html"])
        with zipfile.ZipFile(out / "r01an1819xx0480-rx-dtc-dmac2.zip") as zf:
            self.assertIn("r01an1819xx0480-rx-dtc-dmac2/r_dtc_rx_v4.80_sbom.json", zf.namelist())
        readme = self.readme(out.name)
        self.assertIn(f"FITModules:\r\n{FITMODULES_URL}\r\nRevision: 36100\r\n", readme)
        self.assertIn(f"Doxygen:\r\n{DOXYGEN_URL}\r\nRevision: 36200\r\n", readme)
        # Demos stays no_update: the source demo zip (old name) in the source MP folder
        self.assertIn(f"Demos:\r\n{url}/r01an1819xx0470-rx-dtc-dmac2.zip\r\nRevision: 35333\r\n", readme)

    def test_previous_output_replaced(self):
        stale = make_files(self.tmp / "out" / "20270129_1819_DTC_v4_70", ["stale.txt"])
        self.build()
        self.assertFalse((stale / "stale.txt").exists())
        self.assertTrue((stale / "Readme.txt").is_file())

    def test_output_svn_working_copy_is_not_replaced(self):
        wc = make_files(self.tmp / "out" / "20270129_1819_DTC_v4_70", [".svn/wc.db"])
        with self.assertRaises(MpUpdateError) as ctx:
            self.build()
        self.assertIn("SVN working copy", str(ctx.exception))
        self.assertTrue((wc / ".svn/wc.db").is_file())


if __name__ == "__main__":
    unittest.main()

"""
Tests for the fitmodules_apn step. Uses the fake SVN client from test_fetch.
"""

import io
import json
import shutil
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from fit_release.config import load_config
from fit_release.runner import Options, run
from fit_release.steps.fitmodules_apn import FitModulesApnError
from tests.test_config import VALID
from tests.test_fetch import APN_URL, MP_URL, FakeSvn, make_files

MODULE = "FITModules/r_dtc_rx_v4.70"


class FitModulesApnTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_fapn_")
        self.tmp = Path(self._tmp.name)
        self.mp = make_files(self.tmp / "svn_mp", [
            "Readme.txt", "Doxygen/", "r01an1819xx0470-rx-dtc-dmac2.zip",
            f"{MODULE}/r_config/r_dtc_rx_config.h",
            f"{MODULE}/r_dtc_rx/r_dtc_rx_if.h",
            f"{MODULE}/r_dtc_rx/src/r_dtc_rx.c",
            f"{MODULE}/r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf",
            f"{MODULE}/r_dtc_rx/doc/ja/r01an1819jj0470-rx-dtc-dmac2.pdf",
            "FITModules/r_dtc_rx_v4.70.zip", "FITModules/r_dtc_rx_v4.70.xml",
            "FITModules/r_dtc_rx_v4.70_extend.mdf",
        ])
        self.apn = self.tmp / "svn_apn"
        self.apn.mkdir()
        (self.apn / "r01an1819ej0470-rx-dtc-dmac2.pdf").write_text("NEW english")
        (self.apn / "r01an1819jj0470-rx-dtc-dmac2.pdf").write_text("NEW japanese")
        data = dict(VALID, output_dir=str(self.tmp / "out"))
        (self.tmp / "release.json").write_text(json.dumps(data), encoding="utf-8")
        self.config = load_config(self.tmp / "release.json")
        self.ws = self.tmp / "ws"
        self._out = redirect_stdout(io.StringIO())
        self._err = redirect_stderr(io.StringIO())
        self._out.__enter__()
        self._err.__enter__()

    def tearDown(self):
        self._err.__exit__(None, None, None)
        self._out.__exit__(None, None, None)
        self._tmp.cleanup()

    def build(self):
        svn = FakeSvn({MP_URL: self.mp, APN_URL: self.apn})
        run(self.config, Options(workspace=self.ws, only="fetch"), svn=svn)
        run(self.config, Options(workspace=self.ws, only="fitmodules_apn"), svn=svn)
        return self.ws / "fitmodules_apn" / "FITModules"

    def test_pdfs_replaced_and_zip_rebuilt(self):
        out = self.build()
        self.assertEqual(sorted(p.name for p in out.iterdir()),
                         ["r_dtc_rx_v4.70", "r_dtc_rx_v4.70.xml", "r_dtc_rx_v4.70.zip",
                          "r_dtc_rx_v4.70_extend.mdf"])
        en = out / "r_dtc_rx_v4.70/r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf"
        self.assertEqual(en.read_text(), "NEW english")

        with zipfile.ZipFile(out / "r_dtc_rx_v4.70.zip") as zf:
            names = zf.namelist()
            self.assertEqual(sorted(names), [
                "r_config/r_dtc_rx_config.h",
                "r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf",
                "r_dtc_rx/doc/ja/r01an1819jj0470-rx-dtc-dmac2.pdf",
                "r_dtc_rx/r_dtc_rx_if.h",
                "r_dtc_rx/src/r_dtc_rx.c",
            ])  # no root folder, no directory entries
            self.assertEqual(zf.read("r_dtc_rx/doc/ja/r01an1819jj0470-rx-dtc-dmac2.pdf"), b"NEW japanese")
            self.assertTrue(all(i.compress_type == zipfile.ZIP_DEFLATED for i in zf.infolist()))

        report = json.loads((self.tmp / "out" / "run_report.json").read_text())
        self.assertEqual(report["fitmodules_apn"]["zip_files"], 5)

    def test_pdf_with_other_name_is_replaced(self):
        old = self.mp / MODULE / "r_dtc_rx/doc/en/r01an1819ej0460-rx-dtc-dmac2.pdf"
        (self.mp / MODULE / "r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf").rename(old)
        out = self.build()
        self.assertEqual([p.name for p in (out / "r_dtc_rx_v4.70/r_dtc_rx/doc/en").iterdir()],
                         ["r01an1819ej0470-rx-dtc-dmac2.pdf"])

    def test_source_is_not_modified(self):
        self.build()
        src_pdf = self.ws / "fetch/source_mp" / MODULE / "r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf"
        self.assertEqual(src_pdf.read_text(), "x")  # fetch copy unchanged

    def test_missing_doc_folder_stops(self):
        shutil.rmtree(self.mp / MODULE / "r_dtc_rx/doc/ja")
        with self.assertRaises(FitModulesApnError) as ctx:
            self.build()
        self.assertIn("r_dtc_rx/doc/ja", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

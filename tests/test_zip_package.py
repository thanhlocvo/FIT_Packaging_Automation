"""
Tests for the zip_package step. Fake SVN (test_fetch), and the online SBOM
validation is replaced so nothing is uploaded.
"""

import copy
import hashlib
import io
import json
import re
import tempfile
import unittest
import zipfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from fit_release.config import load_config
from fit_release.runner import Options, run
from fit_release.steps import zip_package
from fit_release.steps.zip_package import ZipPackageError, update_sbom_json, update_sbom_spdx
from tests.test_config import VALID
from tests.test_fetch import APN_URL, DEMOS_URL, MP_URL, FakeSvn, make_files

MODULE = "FITModules/r_dtc_rx_v4.70"
TOP = "r01an1819xx0470-rx-dtc-dmac2"

# shortened copies of the real files (CRLF line endings like the originals)
SBOM_JSON = (
    '{\r\n  "spdxVersion" : "SPDX-2.3",\r\n'
    '  "creationInfo" : {\r\n    "created" : "2025-01-01T00:00:00Z"\r\n  },\r\n'
    '  "name" : "r_dtc_rx_v4.60_sbom",\r\n'
    '  "documentNamespace" : "https://www.renesas.com/spdx/r_dtc_rx_v4.60",\r\n'
    '  "packages" : [ {\r\n'
    '    "checksums" : [ {\r\n      "algorithm" : "SHA256",\r\n      "checksumValue" : "old"\r\n    } ],\r\n'
    '    "licenseDeclared" : "NOASSERTION",\r\n    "name" : "r_dtc_rx_v4.60",\r\n'
    '    "packageFileName" : "r_dtc_rx_v4.60.zip",\r\n    "versionInfo" : "v4.60"\r\n'
    '  } ]\r\n}\r\n'
)
SBOM_SPDX = (
    "SPDXVersion: SPDX-2.3\r\n"
    "DocumentName: r_dtc_rx_v4.60_sbom\r\n"
    "DocumentNamespace: https://www.renesas.com/spdx/r_dtc_rx_v4.60\r\n"
    "Created: 2025-01-01T00:00:00Z\r\n"
    "PackageName: r_dtc_rx_v4.60\r\n"
    "PackageVersion: v4.60\r\n"
    "PackageFileName: r_dtc_rx_v4.60.zip\r\n"
    "PackageChecksum: SHA256: old\r\n"
)


def make_demo_zip(path: Path, top: str, files: dict) -> None:
    with zipfile.ZipFile(path, "w") as zf:
        zf.writestr(f"{top}/", "")
        for name, data in files.items():
            zf.writestr(f"{top}/{name}", data)


class SbomTextTests(unittest.TestCase):
    def test_json_fields(self):
        text = update_sbom_json(SBOM_JSON, "dtc", "4.70", "abc", "2026-12-09T01:02:03Z")
        self.assertIn('"created" : "2026-12-09T01:02:03Z"', text)
        self.assertIn('"name" : "r_dtc_rx_v4.70_sbom"', text)
        self.assertIn('"documentNamespace" : "https://www.renesas.com/spdx/r_dtc_rx_v4.70"', text)
        self.assertIn('"checksumValue" : "abc"', text)
        self.assertIn('"name" : "r_dtc_rx_v4.70",', text)
        self.assertIn('"packageFileName" : "r_dtc_rx_v4.70.zip"', text)
        self.assertIn('"versionInfo" : "v4.70"', text)
        self.assertNotIn("4.60", text)
        self.assertEqual(text.count("\r\n"), SBOM_JSON.count("\r\n"))

    def test_spdx_fields(self):
        text = update_sbom_spdx(SBOM_SPDX, "dtc", "4.70", "abc", "2026-12-09T01:02:03Z")
        self.assertIn("DocumentName: r_dtc_rx_v4.70_sbom\r\n", text)
        self.assertIn("DocumentNamespace: https://www.renesas.com/spdx/r_dtc_rx_v4.70\r\n", text)
        self.assertIn("PackageChecksum: SHA256: abc\r\n", text)
        self.assertIn("Created: 2026-12-09T01:02:03Z\r\n", text)
        self.assertNotIn("4.60", text)

    def test_missing_field_stops(self):
        with self.assertRaises(ZipPackageError) as ctx:
            update_sbom_json(SBOM_JSON.replace('"versionInfo"', '"version"'), "dtc", "4.70", "a", "t")
        self.assertIn('"versionInfo"', str(ctx.exception))
        with self.assertRaises(ZipPackageError) as ctx:
            update_sbom_spdx(SBOM_SPDX + "PackageName: second\r\n", "dtc", "4.70", "a", "t")
        self.assertIn("found 2", str(ctx.exception))


class ZipPackageTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_zip_")
        self.tmp = Path(self._tmp.name)
        self.mp = make_files(self.tmp / "svn_mp", [
            "Readme.txt", "Doxygen/",
            f"{MODULE}/r_dtc_rx/src/r_dtc_rx.c",
            f"{MODULE}/r_dtc_rx/doc/en/r01an1819ej0470-rx-dtc-dmac2.pdf",
            f"{MODULE}/r_dtc_rx/doc/ja/r01an1819jj0470-rx-dtc-dmac2.pdf",
            "FITModules/r_dtc_rx_v4.70.zip", "FITModules/r_dtc_rx_v4.70.xml",
            "FITModules/r_dtc_rx_v4.70_extend.mdf",
        ])
        make_demo_zip(self.mp / f"{TOP}.zip", TOP, {
            "FITDemos/": "", "FITDemos/old_demo.zip": "old demo",
            "FITModules/": "",
            "FITModules/r_dtc_rx_v4.60.zip": "old", "FITModules/r_dtc_rx_v4.60.xml": "old",
            "FITModules/r_dtc_rx_v4.60_extend.mdf": "old",
            "FITModules/r_bsp_rx_v7.50.zip": "other module, kept",
            "r01an1819ej0460-rx-dtc-dmac2.pdf": "old en", "r01an1819jj0460-rx-dtc-dmac2.pdf": "old ja",
            "r_dtc_rx_v4.60_sbom.json": SBOM_JSON, "r_dtc_rx_v4.60_sbom.spdx": SBOM_SPDX,
        })
        self.apn = make_files(self.tmp / "svn_apn", [
            "r01an1819ej0470-rx-dtc-dmac2.pdf", "r01an1819jj0470-rx-dtc-dmac2.pdf"])
        self.trees = {MP_URL: self.mp, APN_URL: self.apn}
        self.ws = self.tmp / "ws"
        self.validated = []
        patch = mock.patch.object(zip_package, "validate_sbom_files",
                                  lambda *args: self.validated.append(args))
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

    def build(self, **changes):
        data = copy.deepcopy(VALID)
        data["output_dir"] = str(self.tmp / "out")
        data.update(changes)
        (self.tmp / "release.json").write_text(json.dumps(data), encoding="utf-8")
        config = load_config(self.tmp / "release.json")
        svn = FakeSvn(self.trees)
        for step in ("fetch", "fitmodules_apn", "zip_package"):
            run(config, Options(workspace=self.ws, only=step, sbom_show_browser=True), svn=svn)
        return self.ws / "zip_package" / f"{TOP}.zip"

    def test_package_content(self):
        out = self.build()
        self.assertEqual(sorted(p.name for p in out.parent.iterdir()), [out.name])  # build dir removed
        with zipfile.ZipFile(out) as zf:
            names = zf.namelist()
            self.assertEqual(names[0], f"{TOP}/")
            self.assertEqual(sorted(names), sorted([
                f"{TOP}/", f"{TOP}/FITDemos/", f"{TOP}/FITModules/",
                f"{TOP}/FITDemos/old_demo.zip",
                f"{TOP}/FITModules/r_bsp_rx_v7.50.zip",
                f"{TOP}/FITModules/r_dtc_rx_v4.70.xml", f"{TOP}/FITModules/r_dtc_rx_v4.70.zip",
                f"{TOP}/FITModules/r_dtc_rx_v4.70_extend.mdf",
                f"{TOP}/r01an1819ej0470-rx-dtc-dmac2.pdf", f"{TOP}/r01an1819jj0470-rx-dtc-dmac2.pdf",
                f"{TOP}/r_dtc_rx_v4.70_sbom.json", f"{TOP}/r_dtc_rx_v4.70_sbom.spdx",
            ]))
            module_zip = zf.read(f"{TOP}/FITModules/r_dtc_rx_v4.70.zip")
            spdx = zf.read(f"{TOP}/r_dtc_rx_v4.70_sbom.spdx").decode()
            sbom = zf.read(f"{TOP}/r_dtc_rx_v4.70_sbom.json").decode()
        checksum = hashlib.sha256(module_zip).hexdigest()
        self.assertIn(f"PackageChecksum: SHA256: {checksum}\r\n", spdx)
        self.assertIn(f'"checksumValue" : "{checksum}"', sbom)
        self.assertRegex(spdx, r"Created: \d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ\r\n")

        # the module zip is the one rebuilt by fitmodules_apn
        built = (self.ws / "fitmodules_apn/FITModules/r_dtc_rx_v4.70.zip").read_bytes()
        self.assertEqual(module_zip, built)

        json_path, spdx_path, image_dir, show = self.validated[0]
        self.assertEqual((json_path.name, spdx_path.name), ("r_dtc_rx_v4.70_sbom.json", "r_dtc_rx_v4.70_sbom.spdx"))
        self.assertEqual(image_dir, self.tmp / "out" / "SBOM_validate_capture")
        self.assertTrue(show)

        report = json.loads((self.tmp / "out" / "run_report.json").read_text())
        self.assertEqual(report["zip_package"]["module_zip_sha256"], checksum)

    def test_new_version_renames_zip_and_folder(self):
        # source package is 4.60; module/APN are 4.70 -> zip and top folder get 0470
        old_top = "r01an1819xx0460-rx-dtc-dmac2"
        old_zip = self.mp / f"{TOP}.zip"
        with zipfile.ZipFile(old_zip) as zf:
            files = {n.split("/", 1)[1]: zf.read(n) for n in zf.namelist() if n.split("/", 1)[1]}
        old_zip.unlink()
        make_demo_zip(self.mp / f"{old_top}.zip", old_top, files)
        out = self.build()
        self.assertEqual(out.name, f"{TOP}.zip")
        with zipfile.ZipFile(out) as zf:
            self.assertTrue(all(n.startswith(f"{TOP}/") for n in zf.namelist()))

    def test_demos_link_replaces_fitdemos(self):
        self.trees[DEMOS_URL] = make_files(self.tmp / "svn_demos", ["dtc_demo_rskrx130.zip", "sub/a.txt"])
        out = self.build(demos={"svn_link": DEMOS_URL, "svn_revision": 5})
        with zipfile.ZipFile(out) as zf:
            demos = sorted(n for n in zf.namelist() if n.startswith(f"{TOP}/FITDemos/"))
        self.assertEqual(demos, [f"{TOP}/FITDemos/", f"{TOP}/FITDemos/dtc_demo_rskrx130.zip",
                                 f"{TOP}/FITDemos/sub/", f"{TOP}/FITDemos/sub/a.txt"])

    def test_missing_sbom_stops(self):
        old_zip = self.mp / f"{TOP}.zip"
        with zipfile.ZipFile(old_zip) as zf:
            files = {n.split("/", 1)[1]: zf.read(n) for n in zf.namelist()
                     if n.split("/", 1)[1] and not n.endswith(".spdx")}
        make_demo_zip(old_zip, TOP, files)
        with self.assertRaises(ZipPackageError) as ctx:
            self.build()
        self.assertIn("_sbom.spdx", str(ctx.exception))
        self.assertEqual(self.validated, [])

    def test_zip_with_wrong_top_folder_stops(self):
        make_demo_zip(self.mp / f"{TOP}.zip", "other_folder", {"a.txt": "x"})
        with self.assertRaises(ZipPackageError) as ctx:
            self.build()
        self.assertIn("other_folder", str(ctx.exception))


if __name__ == "__main__":
    unittest.main()

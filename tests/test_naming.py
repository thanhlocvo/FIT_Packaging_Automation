import tempfile
import unittest
from pathlib import Path

from fit_release.naming import (
    apn_pdf_regex,
    find_apn_pdfs,
    serial_from_demo_zip,
    version_code,
)


class VersionCodeTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(version_code("4.70"), "0470")
        self.assertEqual(version_code("3.12"), "0312")
        self.assertEqual(version_code("10.05"), "1005")
        self.assertEqual(version_code(" 1.00 "), "0100")

    def test_invalid(self):
        for bad in ("4.7", "4_70", "4.700", "470", "v4.70", "a.bc", "100.00", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                version_code(bad)


class ApnPdfRegexTests(unittest.TestCase):
    def test_real_dtc_names(self):
        en = apn_pdf_regex("1819", "english")
        ja = apn_pdf_regex("1819", "japan")
        self.assertTrue(en.match("r01an1819ej0470-rx-dtc-dmac2.pdf"))
        self.assertTrue(ja.match("r01an1819jj0470-rx-dtc-dmac2.pdf"))
        # es / js variants
        self.assertTrue(en.match("r01an1819es0470-rx-dtc-dmac2.pdf"))
        self.assertTrue(ja.match("r01an1819js0470-rx-dtc-dmac2.pdf"))
        # languages are not mixed up
        self.assertFalse(en.match("r01an1819jj0470-rx-dtc-dmac2.pdf"))
        self.assertFalse(ja.match("r01an1819ej0470-rx-dtc-dmac2.pdf"))

    def test_any_version_vs_fixed_version(self):
        any_ver = apn_pdf_regex("1819", "english")
        v480 = apn_pdf_regex("1819", "english", "4.80")
        self.assertTrue(any_ver.match("r01an1819ej0470-rx-dtc-dmac2.pdf"))
        self.assertTrue(any_ver.match("r01an1819ej0480-rx-dtc-dmac2.pdf"))
        self.assertFalse(v480.match("r01an1819ej0470-rx-dtc-dmac2.pdf"))
        self.assertTrue(v480.match("r01an1819ej0480-rx-dtc-dmac2.pdf"))

    def test_look_alike_names_not_matched(self):
        en = apn_pdf_regex("1819", "english")
        ja = apn_pdf_regex("1819", "japan")
        look_alikes = [
            "release_notes.pdf",                    # contains "es"  (old *es*.pdf matched)
            "r_dtc_rx_v4.70_tes.pdf",               # contains "es"
            "dtc-res.pdf",                          # contains "es"
            "rx-dtc-js-demo.pdf",                   # contains "js"  (old *js*.pdf matched)
            "r01an1692ej0312-rx-riic.pdf",          # other module serial
            "r01an1819ej047-rx-dtc.pdf",            # 3-digit version code
            "r01an1819ejabcd-rx-dtc.pdf",           # non-digit version code
            "r01an1819ej0470-rx-dtc-dmac2.zip",     # not a pdf
            "r01an1819xx0470-rx-dtc-dmac2.pdf",     # xx = package, not a language
        ]
        for name in look_alikes:
            with self.subTest(name=name):
                self.assertFalse(en.match(name))
                self.assertFalse(ja.match(name))

    def test_bad_arguments(self):
        with self.assertRaises(ValueError):
            apn_pdf_regex("181", "english")
        with self.assertRaises(ValueError):
            apn_pdf_regex("1819", "french")
        with self.assertRaises(ValueError):
            apn_pdf_regex("1819", "english", "4.7")


class FindApnPdfsTests(unittest.TestCase):
    def test_finds_only_matching_files_in_top_folder(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ("r01an1819ej0470-rx-dtc-dmac2.pdf",
                         "r01an1819jj0470-rx-dtc-dmac2.pdf",
                         "release_notes.pdf",
                         "r_dtc_rx_v4.70_sbom.json"):
                (folder / name).write_text("x")
            (folder / "sub").mkdir()
            (folder / "sub" / "r01an1819ej0460-rx-dtc-dmac2.pdf").write_text("x")

            self.assertEqual([p.name for p in find_apn_pdfs(folder, "1819", "english")],
                             ["r01an1819ej0470-rx-dtc-dmac2.pdf"])
            self.assertEqual([p.name for p in find_apn_pdfs(folder, "1819", "japan")],
                             ["r01an1819jj0470-rx-dtc-dmac2.pdf"])


class SerialFromDemoZipTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(serial_from_demo_zip("r01an1819xx0470-rx-dtc-dmac2.zip"), "1819")
        self.assertEqual(serial_from_demo_zip("r01an1692xx0312-rx-riic.zip"), "1692")
        # full path is fine
        self.assertEqual(serial_from_demo_zip("C:/x/y/r01an1819xx0470-rx-dtc-dmac2.zip"), "1819")

    def test_invalid(self):
        for bad in ("r_dtc_rx_v4.70.zip", "r01an1819ej0470-rx-dtc.pdf", "r01an18xx0470-rx.zip"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                serial_from_demo_zip(bad)


if __name__ == "__main__":
    unittest.main()

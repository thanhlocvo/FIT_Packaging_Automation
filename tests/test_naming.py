import tempfile
import unittest
from pathlib import Path

from fit_release.naming import (
    apn_pdf_regex,
    check_module_name,
    check_release_date,
    demo_zip_folder,
    demo_zip_name,
    detect_module_version,
    find_apn_pdfs,
    module_base,
    module_file_regex,
    module_zip_name,
    mp_folder_name,
    parse_mp_folder_name,
    sbom_names,
    serial_from_demo_zip,
    version_code,
)

DTC_REFERENCE = (Path(__file__).resolve().parent.parent
                 / "reference_material" / "20270129_1819_DTC_v4_70")


class VersionCodeTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(version_code("4.70"), "0470")
        self.assertEqual(version_code("3.12"), "0312")
        self.assertEqual(version_code("10.05"), "1005")
        self.assertEqual(version_code(" 1.00 "), "0100")

    def test_invalid(self):
        for bad in ("4.7", "4_70", "4.700", "470", "v4.70", "a.bc", "100.00", "04.70", ""):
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


class ModuleNameTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check_module_name("dtc"), "dtc")
        self.assertEqual(check_module_name(" DTC "), "dtc")
        self.assertEqual(check_module_name("sci_iic"), "sci_iic")

    def test_invalid(self):
        for bad in ("", "r_dtc", "r_dtc_rx", "dtc_rx", "dtc-dmac2", "dtc_", "_dtc", "dt c", "dtc.rx"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_module_name(bad)


class ReleaseDateTests(unittest.TestCase):
    def test_valid(self):
        self.assertEqual(check_release_date("20270129"), "20270129")
        self.assertEqual(check_release_date(20270129), "20270129")

    def test_invalid(self):
        for bad in ("20271340", "20270230", "2027012", "2027-01-29", "abcdefgh", ""):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                check_release_date(bad)


class DemoZipTests(unittest.TestCase):
    def test_new_version_keeps_suffix(self):
        self.assertEqual(demo_zip_name("r01an1819xx0470-rx-dtc-dmac2.zip", "1819", "4.80"),
                         "r01an1819xx0480-rx-dtc-dmac2.zip")
        self.assertEqual(demo_zip_name("r01an1692xx0312-rx-riic.zip", "1692", "3.13"),
                         "r01an1692xx0313-rx-riic.zip")

    def test_same_version_is_unchanged(self):
        name = "r01an1819xx0470-rx-dtc-dmac2.zip"
        self.assertEqual(demo_zip_name(name, "1819", "4.70"), name)

    def test_full_path_accepted(self):
        self.assertEqual(demo_zip_name("C:/svn/x/r01an1819xx0470-rx-dtc-dmac2.zip", "1819", "4.80"),
                         "r01an1819xx0480-rx-dtc-dmac2.zip")

    def test_wrong_serial_or_name_rejected(self):
        with self.assertRaises(ValueError):
            demo_zip_name("r01an1819xx0470-rx-dtc-dmac2.zip", "1692", "4.80")
        with self.assertRaises(ValueError):
            demo_zip_name("r_dtc_rx_v4.70.zip", "1819", "4.80")

    def test_folder(self):
        self.assertEqual(demo_zip_folder("r01an1819xx0480-rx-dtc-dmac2.zip"),
                         "r01an1819xx0480-rx-dtc-dmac2")
        with self.assertRaises(ValueError):
            demo_zip_folder("r01an1819xx0480-rx-dtc-dmac2.pdf")


class ModuleFileTests(unittest.TestCase):
    def test_names(self):
        self.assertEqual(module_base("dtc", "4.70"), "r_dtc_rx_v4.70")
        self.assertEqual(module_base("DTC", "4.80"), "r_dtc_rx_v4.80")
        self.assertEqual(module_zip_name("riic", "3.12"), "r_riic_rx_v3.12.zip")
        self.assertEqual(sbom_names("dtc", "4.70"),
                         ("r_dtc_rx_v4.70_sbom.json", "r_dtc_rx_v4.70_sbom.spdx"))
        with self.assertRaises(ValueError):
            module_base("dtc", "4.7")

    def test_module_file_regex_matches_all_versions_of_this_module_only(self):
        rx = module_file_regex("dtc")
        for name in ("r_dtc_rx_v4.70", "r_dtc_rx_v4.70.zip", "r_dtc_rx_v4.70.xml",
                     "r_dtc_rx_v4.70.mdf", "r_dtc_rx_v4.70_extend.mdf", "r_dtc_rx_v4.80.zip"):
            with self.subTest(name=name):
                self.assertTrue(rx.match(name))
        for name in ("r_dtc_rx_v4.70_sbom.json", "r_dmac_rx_v4.70.zip", "r_dtc_rx_v4.70.zip.bak",
                     "r_dtc_rx.zip", "r_bsp_v7.50.zip", "r_dtc_rx_v4.7.zip"):
            with self.subTest(name=name):
                self.assertFalse(rx.match(name))


class MpFolderTests(unittest.TestCase):
    def test_build(self):
        self.assertEqual(mp_folder_name("20270129", "1819", "dtc", "4.70"), "20270129_1819_DTC_v4_70")
        self.assertEqual(mp_folder_name("20270315", "1819", "dtc", "4.80"), "20270315_1819_DTC_v4_80")
        self.assertEqual(mp_folder_name("20270129", "1692", "riic", "3.12"), "20270129_1692_RIIC_v3_12")

    def test_build_rejects_bad_values(self):
        for args in (("20271340", "1819", "dtc", "4.70"), ("20270129", "181", "dtc", "4.70"),
                     ("20270129", "1819", "dtc", "4.7"), ("20270129", "1819", "dtc-x", "4.70")):
            with self.subTest(args=args), self.assertRaises(ValueError):
                mp_folder_name(*args)

    def test_parse(self):
        self.assertEqual(parse_mp_folder_name("20270129_1819_DTC_v4_70"),
                         {"release_date": "20270129", "serial": "1819", "name": "dtc", "version": "4.70"})
        self.assertEqual(parse_mp_folder_name("C:/svn/FITModules_MP/20270129_1692_SCI_IIC_v2_10")["name"],
                         "sci_iic")

    def test_parse_and_build_round_trip(self):
        for folder in ("20270129_1819_DTC_v4_70", "20270129_1692_RIIC_v3_12", "20261001_1234_SCI_IIC_v10_05"):
            with self.subTest(folder=folder):
                p = parse_mp_folder_name(folder)
                self.assertEqual(mp_folder_name(p["release_date"], p["serial"], p["name"], p["version"]),
                                 folder)

    def test_parse_rejects_bad_names(self):
        for bad in ("20270129_1692_RIIC_v3_12_v0",   # local copy with an extra suffix
                    "20270129_1819_DTC_v4_70 - Copy", "1819_DTC_v4_70", "20271340_1819_DTC_v4_70"):
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_mp_folder_name(bad)


class DetectModuleVersionTests(unittest.TestCase):
    def make(self, folder, names):
        for name in names:
            (folder / name).write_text("x")

    def test_one_zip(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make(folder, ["r_dtc_rx_v4.70.zip", "r_dtc_rx_v4.70.xml", "r_dtc_rx_v4.70_extend.mdf"])
            (folder / "r_dtc_rx_v4.70").mkdir()
            self.assertEqual(detect_module_version(folder, "dtc"), "4.70")

    def test_none_or_several_zips_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            with self.assertRaises(ValueError):
                detect_module_version(folder, "dtc")          # none
            self.make(folder, ["r_dtc_rx_v4.70.zip", "r_dtc_rx_v4.80.zip"])
            with self.assertRaises(ValueError):
                detect_module_version(folder, "dtc")          # two versions

    def test_other_module_ignored(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            self.make(folder, ["r_dtc_rx_v4.70.zip", "r_dmac_rx_v3.10.zip"])
            self.assertEqual(detect_module_version(folder, "dtc"), "4.70")

    def test_missing_folder(self):
        with self.assertRaises(FileNotFoundError):
            detect_module_version(Path(tempfile.gettempdir()) / "fit_release_no_such_dir", "dtc")

    @unittest.skipUnless(DTC_REFERENCE.is_dir(), "reference_material DTC package not available")
    def test_real_dtc_reference(self):
        info = parse_mp_folder_name(DTC_REFERENCE.name)
        self.assertEqual(info, {"release_date": "20270129", "serial": "1819", "name": "dtc",
                                "version": "4.70"})
        self.assertEqual(detect_module_version(DTC_REFERENCE / "FITModules", "dtc"), "4.70")
        zip_name = next(DTC_REFERENCE.glob("*.zip")).name
        self.assertEqual(serial_from_demo_zip(zip_name), "1819")
        self.assertEqual(demo_zip_name(zip_name, "1819", "4.70"), zip_name)
        self.assertEqual(mp_folder_name(**info), DTC_REFERENCE.name)


if __name__ == "__main__":
    unittest.main()

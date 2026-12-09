import copy
import json
import tempfile
import unittest
from pathlib import Path

from fit_release.config import LATEST, ConfigError, SvnSource, load_config

REPO = Path(__file__).resolve().parent.parent
SVN = "https://172.29.68.10:8001/svn/usbdev"

VALID = {
    "module": {"name": "dtc", "serial": "1819", "version": "4.70", "release_date": "20270129"},
    "source_mp": {"svn_link": f"{SVN}/trunk/FITModules_MP/20270129_1819_DTC_v4_70", "svn_revision": "latest"},
    "apn": {"svn_link": f"{SVN}/branches/APN/RVC_PDF/%5B2027.01.29%5D", "svn_revision": "latest"},
    "apn_compare_base": {"svn_link": f"{SVN}/branches/APN/RVC_PDF/%5B2026.03.30%5D", "svn_revision": 35287},
    "fitmodules": "no_update",
    "demos": "no_update",
    "doxygen": "no_update",
    "peer_review_link": "https://jira.example/confluence/pages/1/Release+Review",
    "target_mp_parent": f"{SVN}/trunk/FITModules_MP",
    "output_dir": "tmp_output/DTC",
}


class ConfigTestCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="fit_release_test_cfg_")
        self.tmp = Path(self._tmp.name)

    def tearDown(self):
        self._tmp.cleanup()

    def write(self, data, name="release.json") -> Path:
        path = self.tmp / name
        if isinstance(data, str):
            path.write_text(data, encoding="utf-8")
        else:
            path.write_text(json.dumps(data), encoding="utf-8")
        return path

    def load(self, data):
        return load_config(self.write(data))

    def problems(self, data) -> list[str]:
        with self.assertRaises(ConfigError) as ctx:
            self.load(data)
        return ctx.exception.problems

    def modified(self, **changes):
        data = copy.deepcopy(VALID)
        for key, value in changes.items():
            if value is None:
                data.pop(key)
            else:
                data[key] = value
        return data


class ValidConfigTests(ConfigTestCase):
    def test_valid_config_loads(self):
        cfg = self.load(VALID)
        self.assertEqual(cfg.module.name, "dtc")
        self.assertEqual(cfg.module.serial, "1819")
        self.assertEqual(cfg.module.version, "4.70")
        self.assertEqual(cfg.source_mp.svn_revision, LATEST)
        self.assertEqual(cfg.apn_compare_base.svn_revision, 35287)
        self.assertIsNone(cfg.fitmodules)  # no_update
        self.assertIsNone(cfg.demos)
        self.assertIsNone(cfg.doxygen)
        self.assertEqual(cfg.output_dir, Path("tmp_output/DTC"))
        self.assertEqual(cfg.source_mp_info["version"], "4.70")

    def test_values_are_cleaned(self):
        data = self.modified(
            module={"name": " DTC ", "serial": "1819", "version": "4.70", "release_date": 20270129},
            apn={"svn_link": f"{SVN}/branches/APN/ ".strip() + "/", "svn_revision": " LATEST "},
            apn_compare_base={"svn_link": f"{SVN}/x", "svn_revision": "35287"},
        )
        cfg = self.load(data)
        self.assertEqual(cfg.module.name, "dtc")
        self.assertEqual(cfg.module.release_date, "20270129")
        self.assertFalse(cfg.apn.svn_link.endswith("/"))
        self.assertEqual(cfg.apn.svn_revision, LATEST)
        self.assertEqual(cfg.apn_compare_base.svn_revision, 35287)

    def test_links_instead_of_no_update(self):
        cfg = self.load(self.modified(
            fitmodules={"svn_link": f"{SVN}/branches/dtc/FITModules", "svn_revision": 36000},
            demos={"svn_link": f"{SVN}/branches/dtc/FITDemos", "svn_revision": "latest"},
        ))
        self.assertEqual(cfg.fitmodules, SvnSource(f"{SVN}/branches/dtc/FITModules", 36000))
        self.assertEqual(cfg.demos.svn_revision, LATEST)
        self.assertIsNone(cfg.doxygen)

    def test_new_version_with_fitmodules_link_is_ok(self):
        data = self.modified(fitmodules={"svn_link": f"{SVN}/x/FITModules", "svn_revision": "latest"})
        data["module"]["version"] = "4.80"
        data["module"]["release_date"] = "20270315"
        self.assertEqual(self.load(data).module.version, "4.80")

    def test_comment_keys_are_ignored(self):
        data = self.modified()
        data["_comment"] = "anything"
        data["module"]["_note"] = "anything"
        self.load(data)


class InvalidConfigTests(ConfigTestCase):
    def test_file_problems(self):
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.tmp / "missing.json")
        self.assertIn("not found", str(ctx.exception))
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.write("{}", name="release.txt"))
        self.assertIn(".json", str(ctx.exception))
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.write('{"module": }'))
        self.assertIn("not valid JSON", str(ctx.exception))
        self.assertIn("line 1", str(ctx.exception))
        with self.assertRaises(ConfigError) as ctx:
            load_config(self.write("[1, 2]"))
        self.assertIn("JSON object", str(ctx.exception))

    def test_missing_and_unknown_top_keys(self):
        data = self.modified(apn=None)
        data["fitmodule"] = "no_update"  # typo
        problems = self.problems(data)
        self.assertIn("apn: missing", problems)
        self.assertTrue(any(p.startswith("fitmodule: unknown key") for p in problems))

    def test_all_problems_reported_together(self):
        data = self.modified(output_dir="", peer_review_link="not a link", demos="no update")
        data["module"]["version"] = "4.7"
        problems = self.problems(data)
        self.assertEqual(len(problems), 4, problems)

    def test_module_values(self):
        cases = {
            "name": "r_dtc",
            "serial": "181",
            "version": "4_70",
            "release_date": "20271340",
        }
        for key, bad in cases.items():
            with self.subTest(key=key):
                data = self.modified()
                data["module"][key] = bad
                problems = self.problems(data)
                self.assertTrue(any(p.startswith(f"module.{key}:") for p in problems), problems)

    def test_svn_source_problems(self):
        cases = [
            ({"svn_link": "C:/local/folder", "svn_revision": 1}, "apn.svn_link"),
            ({"svn_link": f"{SVN}/x", "svn_revision": "head"}, "apn.svn_revision"),
            ({"svn_link": f"{SVN}/x", "svn_revision": 0}, "apn.svn_revision"),
            ({"svn_link": f"{SVN}/x", "svn_revision": True}, "apn.svn_revision"),
            ({"svn_link": f"{SVN}/x"}, "apn.svn_revision: missing"),
            ({"svn_link": f"{SVN}/x", "svn_revision": 1, "revision": 2}, "apn.revision: unknown key"),
            ("latest", "apn: must be an object"),
        ]
        for value, expected in cases:
            with self.subTest(value=value):
                problems = self.problems(self.modified(apn=value))
                self.assertTrue(any(p.startswith(expected) for p in problems), problems)

    def test_no_update_spelling(self):
        for bad in ("no update", "No_Update", "none", ""):
            with self.subTest(bad=bad):
                problems = self.problems(self.modified(doxygen=bad))
                self.assertTrue(any(p.startswith("doxygen:") for p in problems), problems)

    def test_source_mp_must_match_module(self):
        data = self.modified(source_mp={"svn_link": f"{SVN}/trunk/FITModules_MP/20270129_1692_RIIC_v3_12",
                                        "svn_revision": "latest"})
        problems = self.problems(data)
        self.assertTrue(any("module 'riic'" in p for p in problems), problems)
        self.assertTrue(any("serial 1692" in p for p in problems), problems)

    def test_source_mp_folder_name_must_be_valid(self):
        data = self.modified(source_mp={"svn_link": f"{SVN}/trunk/FITModules_MP/20270129_1819_DTC_v4_70 - Copy",
                                        "svn_revision": "latest"})
        problems = self.problems(data)
        self.assertTrue(any(p.startswith("source_mp.svn_link:") for p in problems), problems)

    def test_new_version_with_no_update_fitmodules_stops(self):
        data = self.modified()
        data["module"]["version"] = "4.80"
        problems = self.problems(data)
        self.assertEqual(len(problems), 1, problems)
        self.assertIn("fitmodules is \"no_update\"", problems[0])
        self.assertIn("version 4.70", problems[0])
        self.assertIn("module.version is 4.80", problems[0])


class RealConfigTests(unittest.TestCase):
    def test_dtc_v4_70_json_loads(self):
        cfg = load_config(REPO / "DTC_Config" / "DTC_v4_70.json")
        self.assertEqual((cfg.module.name, cfg.module.version), ("dtc", "4.70"))
        self.assertEqual(cfg.source_mp_info["serial"], "1819")


if __name__ == "__main__":
    unittest.main()

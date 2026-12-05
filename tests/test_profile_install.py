"""The profiles' install block (where the installer finds and puts each
product). For Inventor it must name exactly what the installer assumed
before it existed; AutoCAD's values are measured (2026-12-05)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LIB = ROOT / "scripts" / "lib"
sys.path.insert(0, str(LIB))
import profile as prof  # noqa: E402
import create_installer  # noqa: E402

GOOD = {"schema": 1, "product": "x", "name": "X",
        "graphics": {"dxvk": False, "vkd3d_proton": False, "d3dcompiler_47": "native,builtin"}}


class Shipped(unittest.TestCase):
    def test_every_profile_has_install(self):
        for p in prof.products():
            self.assertEqual(set(prof.load(p)["install"]), {"prefix", "app", "update", "exe"}, p)

    def test_inventor_is_what_the_installer_assumed(self):
        inv = prof.load("inventor")
        self.assertEqual(inv["install"]["prefix"], "wine-inventor")
        self.assertIn('"$HOME/.wine-inventor$INV_YEAR"', (ROOT / "scripts/install.sh").read_text())
        self.assertEqual(prof.image_app(inv), "inventor")
        self.assertEqual(prof.image_app(inv, "cs-CZ"), "inventor")
        self.assertIn("-iname '%s'" % inv["install"]["update"], (LIB / "media.sh").read_text())
        self.assertEqual(prof.exe_path(inv, 2027), "Program Files/Autodesk/Inventor 2027/Bin/Inventor.exe")
        self.assertIn('"$d/Bin/Inventor.exe"', (LIB / "common.sh").read_text())

    def test_autocad_measured(self):
        acad = prof.load("autocad")
        self.assertEqual(prof.image_app(acad), "acad.en-US")       # manifest/app.acad.en-US.xml
        self.assertEqual(prof.image_app(acad, "de-DE"), "acad.de-DE")
        import fnmatch
        self.assertTrue(fnmatch.fnmatch("AutoCAD_2027.1.1_Update.exe".lower(), acad["install"]["update"].lower()))
        self.assertEqual(prof.exe_path(acad, 2027), "Program Files/Autodesk/AutoCAD 2027/acad.exe")

    def test_revit(self):
        rvt = prof.load("revit")
        import fnmatch
        self.assertTrue(fnmatch.fnmatch("Revit_2027_4_0.exe".lower(), rvt["install"]["update"].lower()))
        self.assertEqual(prof.exe_path(rvt, 2027), "Program Files/Autodesk/Revit 2027/Revit.exe")

    def test_create_installer_codes(self):
        for name, product in (("Create_Installer_ACD_2027_1_1_English_WIN64.exe", "autocad"),
                              ("Create_Installer_RVT_2027_4_Czech_WIN64.exe", "revit"),
                              ("Create_Installer_INVPROSA_2026_4_1_English_WIN64.exe", "inventor")):
            c = create_installer.classify(name)
            self.assertEqual((c["product"], c["role"]), (product, "product"), name)

    def test_install_sh_still_refuses_other_products(self):
        # this step only names the data; install.sh installs Inventor alone
        text = (ROOT / "scripts/install.sh").read_text()
        self.assertIn('[ "$ci_product" = inventor ] ||', text)
        self.assertIn("it gets its own prefix, not through this installer (yet)", text)


class Validation(unittest.TestCase):
    def check(self, install):
        with tempfile.TemporaryDirectory() as d:
            data = dict(GOOD, install=install)
            Path(d, "x.json").write_text(json.dumps(data))
            env = dict(os.environ, INV_PROFILES_DIR=d)
            return subprocess.run(["python3", "-I", str(LIB / "profile.py"), "check"], env=env,
                                  capture_output=True, text=True)

    def test_good(self):
        r = self.check({"prefix": "wine-x", "app": "x.{lang}", "update": "X_*.exe", "exe": "Program Files/X {year}/x.exe"})
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_bad(self):
        for bad, why in (({"prefix": "/home/x"}, "install.prefix"),
                         ({"exe": "Program Files/X/x.exe"}, "install.exe"),
                         ({"exe": "../{year}/x.exe"}, "install.exe"),
                         ({"update": "WF5/X_*.exe"}, "install.update"),
                         ({"other": "x"}, "install: prefix"),
                         ({"app": ""}, "install.app")):
            r = self.check(bad)
            self.assertNotEqual(r.returncode, 0, bad)
            self.assertIn(why, r.stderr, bad)


if __name__ == "__main__":
    unittest.main()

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
        self.assertEqual(prof.image_app(inv), "inventor")
        self.assertEqual(prof.image_app(inv, "cs-CZ"), "inventor")
        self.assertEqual(prof.exe_path(inv, 2027), "Program Files/Autodesk/Inventor 2027/Bin/Inventor.exe")

    def test_common_sh_writes_inventors_values_as_the_profile_has_them(self):
        # common.sh writes Inventor's values itself (no profile lookup on
        # Inventor's path); they must be the profile's
        def values(product):
            script = 'source scripts/lib/common.sh; for v in INV_PRODUCT_NAME INV_PREFIX_STEM INV_PRODUCT_EXE ' \
                     'INV_UPDATE_GLOB INV_IMAGE_APP; do printf "%s=%s\\n" "$v" "${!v}"; done'
            env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
            env.update(INV_PRODUCT=product, HOME=tempfile.mkdtemp())
            out = subprocess.run(["bash", "-c", script], cwd=str(ROOT), env=env, capture_output=True, text=True)
            self.assertEqual(out.returncode, 0, out.stderr)
            return dict(l.split("=", 1) for l in out.stdout.splitlines())
        inv = prof.load("inventor")
        self.assertEqual(values("inventor"), {
            "INV_PRODUCT_NAME": inv["name"], "INV_PREFIX_STEM": inv["install"]["prefix"],
            "INV_PRODUCT_EXE": inv["install"]["exe"], "INV_UPDATE_GLOB": inv["install"]["update"],
            "INV_IMAGE_APP": inv["install"]["app"]})
        acad = values("autocad")
        self.assertEqual((acad["INV_PREFIX_STEM"], acad["INV_UPDATE_GLOB"]), ("wine-autocad", "AutoCAD_*_Update.exe"))

    def test_has_app_with_language(self):
        with tempfile.TemporaryDirectory() as d:
            m = Path(d, "manifest")
            m.mkdir()
            (m / "app.acad.en-US.xml").write_text("<x/>")
            self.assertTrue(create_installer.has_app(d, "acad.{lang}"))
            self.assertFalse(create_installer.has_app(d, "inventor"))
            self.assertTrue(create_installer.has_app(d, "acad.en-US"))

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

    def test_status_per_product(self):
        # Inventor supported, AutoCAD beta (v0.5.0), Revit experimental
        self.assertEqual({p: prof.load(p).get("status", "supported") for p in prof.products()},
                         {"autocad": "beta", "inventor": "supported", "revit": "experimental"})
        text = (ROOT / "scripts/install.sh").read_text()
        self.assertIn('if [ "$want_status" != supported ] && [ "$want_status" != beta ] && '
                      '[ -z "${INV_EXPERIMENTAL_PRODUCTS:-}" ]; then', text)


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

"""scripts/launch.sh --product and its old name launch-inventor.sh (2026-12-05).
Fake prefixes in a temporary HOME; nothing reaches Wine: each run stops at a
check before the first wine call."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def touch(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")
    return p


class LaunchProduct(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, script, *args, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "WINE"))}
        env.update(HOME=str(self.home), USER="tester", XDG_CONFIG_HOME=str(self.home / ".config"),
                   INV_LOGDIR=str(self.home / "logs"), **extra)
        return subprocess.run(["bash", str(ROOT / "scripts" / script)] + list(args), env=env,
                              capture_output=True, text=True, timeout=60)

    def test_old_name_is_launch_with_inventor(self):
        text = (ROOT / "scripts" / "launch-inventor.sh").read_text()
        self.assertIn('/launch.sh" --product inventor "$@"', text)
        # an Inventor prefix without its licensing service: both stop at the same check
        touch(self.home / ".wine-inventor2027/drive_c/Program Files/Autodesk/Inventor 2027/Bin/Inventor.exe")
        for script, args in (("launch-inventor.sh", ()), ("launch.sh", ("--product", "inventor"))):
            r = self.run_script(script, *args, INV_YEAR="2027")
            self.assertIn("AdskLicensing not found", r.stdout + r.stderr, script)
            self.assertNotEqual(r.returncode, 0)

    def test_old_name_wins_over_an_exported_product(self):
        touch(self.home / ".wine-inventor2027/drive_c/Program Files/Autodesk/Inventor 2027/Bin/Inventor.exe")
        r = self.run_script("launch-inventor.sh", INV_YEAR="2027", INV_PRODUCT="autocad")
        self.assertIn("AdskLicensing not found", r.stdout + r.stderr)

    def test_beta_and_experimental_products(self):
        # AutoCAD is beta: it starts without the switch
        touch(self.home / ".wine-autocad2027/drive_c/Program Files/Autodesk/AutoCAD 2027/acad.exe")
        r = self.run_script("launch.sh", "--product", "autocad", "--year", "2027")
        out = r.stdout + r.stderr
        self.assertNotIn("not part of this project yet", out)
        self.assertNotIn("prefix not built", out)          # acad.exe found in ~/.wine-autocad2027
        self.assertIn("AdskLicensing not found", out)
        # Revit is experimental: only with INV_EXPERIMENTAL_PRODUCTS=1
        touch(self.home / ".wine-revit2027/drive_c/Program Files/Autodesk/Revit 2027/Revit.exe")
        r = self.run_script("launch.sh", "--product", "revit", "--year", "2027")
        self.assertIn("starting Revit is not part of this project yet", r.stdout + r.stderr)
        self.assertNotEqual(r.returncode, 0)
        r = self.run_script("launch.sh", "--product", "revit", "--year", "2027", INV_EXPERIMENTAL_PRODUCTS="1")
        self.assertIn("AdskLicensing not found", r.stdout + r.stderr)

    def test_missing_program(self):
        r = self.run_script("launch.sh", "--product", "autocad", "--year", "2027", INV_EXPERIMENTAL_PRODUCTS="1")
        self.assertIn("prefix not built:", r.stdout + r.stderr)
        self.assertIn("acad.exe missing", r.stdout + r.stderr)

    def test_help(self):
        r = self.run_script("launch.sh", "--help")
        self.assertEqual(r.returncode, 0)
        self.assertIn("--product", r.stdout)


if __name__ == "__main__":
    unittest.main()

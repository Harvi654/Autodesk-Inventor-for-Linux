"""The app menu entry of a product other than Inventor (AutoCAD beta,
v0.5.0): install-desktop-integration.sh with INV_PRODUCT=autocad. Fake
prefix in a temporary HOME; desktop tools may be missing (they are optional)."""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "install-desktop-integration.sh"


class AutocadEntry(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        self.prefix = self.home / ".wine-autocad2027"
        exe = self.prefix / "drive_c" / "Program Files" / "Autodesk" / "AutoCAD 2027" / "acad.exe"
        exe.parent.mkdir(parents=True)
        exe.write_bytes(b"")

    def tearDown(self):
        self.tmp.cleanup()

    def run_script(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "XDG_"))}
        env.update(HOME=str(self.home), USER="tester", INV_PRODUCT="autocad", INV_YEAR="2027",
                   INV_PREFIX=str(self.prefix), INV_LOGDIR=str(self.home / "logs"))
        return subprocess.run(["bash", str(SCRIPT)] + list(args), env=env, capture_output=True, text=True, timeout=60)

    def test_entry_and_uninstall(self):
        r = self.run_script()
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        entry = self.home / ".local/share/applications/autodesk-autocad-2027.desktop"
        text = entry.read_text()
        self.assertIn("Name=Autodesk AutoCAD 2027", text)
        self.assertIn("Exec=env INV_PREFIX=%s %s --product autocad --year 2027 %%F"
                      % (self.prefix, self.home / ".local/bin/winum-launch"), text)
        self.assertIn("StartupWMClass=acad.exe", text)
        self.assertEqual(os.readlink(self.home / ".local/bin/winum-launch"), str(ROOT / "scripts" / "launch.sh"))
        # Inventor's entries and file types are not touched
        self.assertFalse((self.home / ".local/share/applications/autodesk-inventor-2027.desktop").exists())
        self.assertFalse((self.home / ".local/share/mime/packages/autodesk-inventor.xml").exists())
        r = self.run_script("--uninstall")
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertFalse(entry.exists())

    def test_no_entry_without_autocad(self):
        (self.prefix / "drive_c" / "Program Files" / "Autodesk" / "AutoCAD 2027" / "acad.exe").unlink()
        r = self.run_script()
        self.assertIn("no Autodesk AutoCAD 2027 in", r.stdout + r.stderr)
        self.assertFalse((self.home / ".local/share/applications/autodesk-autocad-2027.desktop").exists())


if __name__ == "__main__":
    unittest.main()

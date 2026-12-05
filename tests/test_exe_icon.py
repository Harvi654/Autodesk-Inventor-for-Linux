"""exe-icon.py finds the icon groups also under a language folder (acad.exe,
2026-12-05); 7z itself is not run here."""
import importlib.util
import os
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("exe_icon", ROOT / "scripts" / "lib" / "exe-icon.py")
exe_icon = importlib.util.module_from_spec(spec)
spec.loader.exec_module(exe_icon)


class IconDirs(unittest.TestCase):
    def layout(self, *dirs):
        tmp = tempfile.mkdtemp()
        for d in dirs:
            os.makedirs(os.path.join(tmp, d))
        return tmp

    def test_top_level(self):          # Inventor.exe
        r = self.layout("GROUP_ICON", "ICON", "VERSION")
        self.assertEqual(exe_icon.icon_dirs(r), (os.path.join(r, "GROUP_ICON"), os.path.join(r, "ICON")))

    def test_language_folders(self):   # acad.exe
        r = self.layout("1033/GROUP_ICON", "1033/ICON", "2052/GROUP_ICON", "2052/ICON")
        self.assertEqual(exe_icon.icon_dirs(r), (os.path.join(r, "1033", "GROUP_ICON"), os.path.join(r, "1033", "ICON")))

    def test_top_level_wins(self):
        r = self.layout("GROUP_ICON", "ICON", "1033/GROUP_ICON", "1033/ICON")
        self.assertEqual(exe_icon.icon_dirs(r)[0], os.path.join(r, "GROUP_ICON"))

    def test_none(self):
        with self.assertRaises(SystemExit):
            exe_icon.icon_dirs(self.layout("VERSION"))


if __name__ == "__main__":
    unittest.main()

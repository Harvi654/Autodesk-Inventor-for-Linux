"""The graphical installer's download list (scripts/gui/installer.py) with
Create Installer as the documented way: found in Downloads, preferred over a
browser download of the same release, its built image offered for repairs.
GTK is replaced by stubs; only the module-level helpers and the selection
are tested, no window."""
import importlib.util
import os
import sys
import tempfile
import types
import unittest
from pathlib import Path

from image_fixture import ROOT, app_xml, write

GUI = ROOT / "scripts" / "gui" / "installer.py"


def load_gui():
    gi = types.ModuleType("gi")
    gi.require_version = lambda *a: None
    repo = types.ModuleType("gi.repository")

    class Any:
        def __init__(self, *a, **k):
            pass

        def __getattr__(self, name):
            return Any()

        def __call__(self, *a, **k):
            return None

    glib = Any()
    glib.UserDirectory = types.SimpleNamespace(DIRECTORY_DOWNLOAD=0, DIRECTORY_DESKTOP=1)
    glib.get_user_special_dir = lambda d: None
    gtk = types.SimpleNamespace(ApplicationWindow=object, Application=object)
    for name, mod in (("Gio", Any()), ("GLib", glib), ("Gtk", gtk), ("Pango", Any())):
        setattr(repo, name, mod)
    saved = {k: sys.modules.get(k) for k in ("gi", "gi.repository")}
    sys.modules["gi"] = gi
    sys.modules["gi.repository"] = repo
    try:
        spec = importlib.util.spec_from_file_location("inventor_gui", GUI)
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)
    finally:
        for k, v in saved.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v
    return mod


class Downloads(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.old_home = os.environ.get("HOME")
        os.environ["HOME"] = str(self.home)
        self.addCleanup(lambda: os.environ.__setitem__("HOME", self.old_home))
        self.gui = load_gui()
        self.dl = self.home / "Downloads"
        self.dl.mkdir()

    def test_create_installer_found_and_preferred(self):
        ci = self.dl / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe"
        ci.write_text("x")
        db = self.dl / "Inventor_Professional_2027_English_Win_64bit_db_002_002.7z"
        db.write_text("x")
        acad = self.dl / "Create_Installer_ACD_2027_English_WIN64.exe"
        acad.write_text("x")
        vault = self.dl / "Create_Installer_PLC0000006_2027_1_English_WIN64.exe"
        vault.write_text("x")
        found = dict(self.gui.find_downloads())
        self.assertEqual(found[str(ci)], "Create Installer")
        self.assertEqual(found[str(vault)], "add-on: Autodesk Vault Basic client")
        self.assertEqual(found[str(db)], "product")
        self.assertNotIn(str(acad), found, "AutoCAD's Create Installer is not Inventor's")
        chosen = self.gui.Installer.default_selection(None, list(found.items()), "2027")
        self.assertEqual(chosen, {str(ci)}, "the browser download would be a second image of 2027; "
                                            "an add-on is ticked by hand")

    def test_image_built_earlier_is_offered(self):
        media = self.home / "media"
        self.gui.MEDIA[0] = str(media)
        work = media / "Create_Installer_INVPROSA_2027_2_English_WIN64"
        write(work, "image/manifest/app.inventor.xml", app_xml("Autodesk Inventor Professional 2027", []))
        self.assertEqual(self.gui.cached_media(), [], "no .complete mark yet")
        (work / ".complete").write_text("{}")
        self.assertEqual(self.gui.cached_media(), [str(work / "image")])

    def test_install_gets_the_media_folder(self):
        text = GUI.read_text()
        self.assertIn('args += ["--prefix", prefix, "--media-dir", media_dir()] + sel', text)
        self.assertIn("create_installer=self.create_installer_selected()", text)


if __name__ == "__main__":
    unittest.main()

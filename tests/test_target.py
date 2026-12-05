"""What an installation run is for (scripts/lib/target.py): the product of
the downloads, the programs in a prefix, one program per prefix. Synthetic
files only."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
import target  # noqa: E402
from test_image_release import manifest, product_image  # noqa: E402

TARGET = ROOT / "scripts" / "lib" / "target.py"


def touch(p):
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"")
    return p


def acad_image(root):
    manifest(root / "manifest" / "app.acad.en-US.xml", packages=["x64/acad/manifest.xml"])
    (root / "setup.xml").write_text("<Setup/>")
    return root


class Downloads(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.d = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_create_installers(self):
        self.assertEqual(target.download_product(str(touch(self.d / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe"))),
                         ("inventor", "2027"))
        self.assertEqual(target.download_product(str(touch(self.d / "Create_Installer_ACD_2027_1_1_English_WIN64.exe"))),
                         ("autocad", "2027"))
        # an add-on counts as the product whose prefix it goes into
        self.assertEqual(target.download_product(str(touch(self.d / "Create_Installer_PLC0000006_2027_1_English_WIN64.exe"))),
                         ("inventor", "2027"))

    def test_browser_download_and_updates(self):
        self.assertEqual(target.download_product(str(touch(self.d / "Inventor_Professional_2027_English_Win_64bit_db_002_002.7z"))),
                         ("inventor", "2027"))
        self.assertIsNone(target.download_product(str(touch(self.d / "AutoCAD_2027.1.1_Update.exe"))))
        self.assertIsNone(target.download_product(str(touch(self.d / "something.exe"))))

    def test_images(self):
        inv = self.d / "inv"
        product_image(inv, "Inventor Core 2027", "31.0.19200.0")
        self.assertEqual(target.download_product(str(inv)), ("inventor", "2027"))
        acad = acad_image(self.d / "acad")
        self.assertEqual(target.download_product(str(acad)), ("autocad", ""))
        # a folder holding an image a few levels down
        self.assertEqual(target.download_product(str(acad.parent / "acad")), ("autocad", ""))

    def test_together(self):
        a = touch(self.d / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe")
        v = touch(self.d / "Create_Installer_PLC0000006_2027_1_English_WIN64.exe")
        u = touch(self.d / "Inventor_2027.3_Update.exe")
        self.assertEqual(target.downloads_product([str(a), str(v), str(u)]), ("inventor", "2027"))
        c = touch(self.d / "Create_Installer_ACD_2027_1_1_English_WIN64.exe")
        with self.assertRaises(ValueError) as e:
            target.downloads_product([str(a), str(c)])
        self.assertIn("Autodesk AutoCAD", str(e.exception))
        # Inventor's update names its release, as before; an AutoCAD update is not known yet
        self.assertEqual(target.downloads_product([str(u)]), ("inventor", "2027"))
        self.assertIsNone(target.downloads_product([str(touch(self.d / "AutoCAD_2027.1.1_Update.exe"))]))

    def test_cli_exit_codes(self):
        a = touch(self.d / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe")
        c = touch(self.d / "Create_Installer_ACD_2027_1_1_English_WIN64.exe")
        u = touch(self.d / "AutoCAD_2027.1.1_Update.exe")
        run = lambda *a: subprocess.run(["python3", "-I", str(TARGET)] + [str(x) for x in a],
                                        capture_output=True, text=True)
        r = run("product", a)
        self.assertEqual((r.returncode, r.stdout), (0, "inventor\t2027\n"))
        self.assertEqual(run("product", u).returncode, 1)
        self.assertEqual(run("product", a, c).returncode, 2)


class Prefix(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.p = Path(self.tmp.name) / "prefix"

    def tearDown(self):
        self.tmp.cleanup()

    def test_found_by_main_program(self):
        self.assertEqual(target.prefix_products(str(self.p)), set())
        touch(self.p / "drive_c/Program Files/Autodesk/AutoCAD 2027/acad.exe")
        self.assertEqual(target.prefix_products(str(self.p)), {("autocad", "2027")})
        self.assertIn("one program per prefix", target.check(str(self.p), "inventor", "2027"))
        self.assertIsNone(target.check(str(self.p), "autocad", "2027"))
        self.assertIn("one release per prefix", target.check(str(self.p), "autocad", "2028"))

    def test_record(self):
        target.record(str(self.p), "inventor", "2027")
        self.assertEqual((self.p / ".inventor-on-linux" / "product").read_text(), "inventor 2027\n")
        self.assertEqual(target.prefix_products(str(self.p)), {("inventor", "2027")})
        self.assertIsNone(target.check(str(self.p), "inventor", "2027"))
        self.assertIn("one program per prefix", target.check(str(self.p), "revit", "2027"))

    def test_inventor_prefix(self):
        touch(self.p / "drive_c/Program Files/Autodesk/Inventor 2027/Bin/Inventor.exe")
        self.assertEqual(target.prefix_products(str(self.p)), {("inventor", "2027")})
        self.assertIsNone(target.check(str(self.p), "inventor", "2027"))


class InstallSh(unittest.TestCase):
    """install.sh stops before anything is installed (synthetic HOME)."""
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        (self.root / "home").mkdir()

    def tearDown(self):
        self.tmp.cleanup()

    def run_install_env(self, extra, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=str(self.root / "home"), USER="tester", INV_DISTRO="unsupported",
                   XDG_CACHE_HOME=str(self.root / "cache"), **extra)
        return subprocess.run(["bash", str(ROOT / "scripts" / "install.sh"), "--skip-packages", "--skip-wine",
                               "--no-desktop"] + [str(a) for a in args],
                              env=env, text=True, capture_output=True, timeout=60)

    def run_install(self, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=str(self.root / "home"), USER="tester", INV_DISTRO="unsupported",
                   XDG_CACHE_HOME=str(self.root / "cache"))
        return subprocess.run(["bash", str(ROOT / "scripts" / "install.sh"), "--skip-packages", "--skip-wine",
                               "--no-desktop"] + [str(a) for a in args],
                              env=env, text=True, capture_output=True, timeout=60)

    def test_autocad_image_is_not_installed_as_inventor(self):
        # an unpacked AutoCAD image goes to AutoCAD's own prefix (beta since
        # v0.5.0), never into an Inventor prefix
        img = acad_image(self.root / "Downloads" / "AutoCAD")
        r = self.run_install(img)
        out = r.stdout + r.stderr
        self.assertIn("the downloads are for autocad", out)
        self.assertEqual(out.count("AutoCAD is in beta here"), 1, out)
        self.assertNotIn(".wine-inventor", out)
        self.assertNotEqual(r.returncode, 0)   # phase 1 stops (distribution)
        self.assertEqual(sorted(p.name for p in (self.root / "home").iterdir() if not p.name.startswith(".cache")), [])

    def test_experimental_product_stops(self):
        r = self.run_install(touch(self.root / "Create_Installer_RVT_2027_4_English_WIN64.exe"))
        out = r.stdout + r.stderr
        self.assertIn("the download is Autodesk Revit", out)
        self.assertIn("nothing was installed", out)

    def test_two_products(self):
        r = self.run_install(touch(self.root / "Create_Installer_ACD_2027_1_1_English_WIN64.exe"),
                             touch(self.root / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe"))
        self.assertIn("downloads of several products", r.stdout + r.stderr)

    def test_experimental_autocad_gets_its_own_prefix_and_release(self):
        env_extra = {"INV_EXPERIMENTAL_PRODUCTS": "1"}
        r = self.run_install_env(env_extra, touch(self.root / "Create_Installer_ACD_2027_1_1_English_WIN64.exe"))
        out = r.stdout + r.stderr
        self.assertIn("the downloads are for autocad", out)
        self.assertIn("downloads are AutoCAD 2027 - installing AutoCAD 2027 into", out)
        self.assertEqual(out.count("AutoCAD is in beta here"), 1, out)   # restarted twice, said once
        self.assertIn(".wine-autocad2027", out)
        self.assertNotEqual(r.returncode, 0)   # then phase 1 stops (distribution)
        self.assertFalse((self.root / "home" / ".wine-autocad2027").exists())

    def test_product_option_must_match_the_download(self):
        r = self.run_install_env({"INV_EXPERIMENTAL_PRODUCTS": "1"}, "--product", "autocad",
                                 touch(self.root / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe"))
        self.assertIn("--product autocad, but the download is inventor's", r.stdout + r.stderr)

    def test_prefix_with_autocad_refuses_inventor(self):
        pre = self.root / "home" / ".wine-x"
        touch(pre / "drive_c/Program Files/Autodesk/AutoCAD 2027/acad.exe")
        touch(pre / ".odis-install-state.json")
        img = self.root / "Downloads" / "Inventor"
        product_image(img, "Inventor Core 2027", "31.0.19200.0")
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        # a supported distribution would install packages first; the check
        # comes in phase 1, so give one and skip the packages
        env.update(HOME=str(self.root / "home"), USER="tester", INV_DISTRO="arch", INV_YEAR="2027",
                   XDG_CACHE_HOME=str(self.root / "cache"))
        r = subprocess.run(["bash", str(ROOT / "scripts" / "install.sh"), "--skip-packages", "--skip-wine",
                            "--no-desktop", "--prefix", str(pre), str(img)],
                           env=env, text=True, capture_output=True, timeout=60)
        out = r.stdout + r.stderr
        if os.geteuid() == 0:
            self.skipTest("phase 1 stops at the sudo check first when run as root")
        self.assertIn("already holds Autodesk AutoCAD 2027 - one program per prefix", out)
        self.assertNotEqual(r.returncode, 0)


if __name__ == "__main__":
    unittest.main()

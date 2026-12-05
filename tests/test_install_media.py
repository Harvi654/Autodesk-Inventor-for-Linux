"""Run install.sh with synthetic media and stub package installation."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

import image_fixture as fx
from shell_fixture import shell_script


class InstallMedia(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.project = self.root / "project"
        self.scripts = self.project / "scripts"
        self.scripts.mkdir(parents=True)
        self.install = self.scripts / "install.sh"
        shutil.copyfile(fx.ROOT / "scripts/install.sh", self.install)
        (self.scripts / "lib").symlink_to(fx.ROOT / "scripts/lib", target_is_directory=True)
        # the product profiles: install.sh asks scripts/lib/target.py for the
        # downloads' product, which reads them next to lib/ (not through the link)
        (self.scripts / "profiles").symlink_to(fx.ROOT / "scripts/profiles", target_is_directory=True)
        (self.project / "wine").symlink_to(fx.ROOT / "wine", target_is_directory=True)
        fx.write(self.scripts, "finish-install.sh", shell_script("#!/bin/bash\nexit 0\n"))
        fx.write(self.scripts, "install-from-image.py",
                 'import os, sys\nwith open(os.environ["INSTALL_CALLS"], "a") as out:\n'
                 '    print(sys.argv[1], file=out)\n')
        self.calls = self.root / "calls"
        self.env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "XDG_"))}
        self.env.update(HOME=str(self.root), INV_YEAR="2027", INV_DISTRO="arch",
                        XDG_CACHE_HOME=str(self.root / ".cache"), INSTALL_CALLS=str(self.calls))

    def image(self, folder):
        fx.write(folder, "manifest/app.inventor.xml", fx.app_xml("Inventor", []))
        return folder

    def install_media(self, *inputs):
        if os.geteuid() == 0:
            self.skipTest("install.sh refuses to run as root")
        return subprocess.run(
            ["bash", str(self.install), "--skip-packages", "--skip-wine", "--no-desktop",
             "--accept-autodesk-terms", *map(str, inputs)], env=self.env,
            capture_output=True, text=True, timeout=30,
        )

    def test_prefix_without_a_value_reports_the_missing_folder(self):
        result = subprocess.run(["bash", str(self.install), "--prefix"], env=self.env,
                                capture_output=True, text=True, timeout=30)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("--prefix needs a folder", result.stderr)
        self.assertNotIn("unbound variable", result.stderr)

    def test_refuses_two_different_images_of_the_same_year(self):
        first = self.image(self.root / "first image")
        second = self.image(self.root / "second image")
        result = self.install_media(first, second)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"two Inventor 2027 install images given: {first}, {second} - give one",
                      result.stdout + result.stderr)
        self.assertFalse(self.calls.exists())

    def test_installing_download_and_its_cached_image_runs_once(self):
        download = fx.write(self.root, "Inventor_2027.7z", b"archive")
        cache = self.root / ".cache/inventor-on-linux/media/Inventor_2027"
        image = self.image(cache / "image")
        stamp = fx.load_installer().odis.media_stamp([download])
        fx.write(cache, ".unpacked", stamp + "\n")
        result = self.install_media(download, image)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(self.calls.read_text().splitlines(), [str(image)])

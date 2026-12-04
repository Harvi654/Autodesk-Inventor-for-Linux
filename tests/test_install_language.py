"""The installation language comes from the download (issue #53: a Spanish
download was installed as en-US, its InvPrivateLoc es-ES package was
skipped, and Inventor quit with "Could Not Load UTxRes").

Synthetic images only (tests/image_fixture.py)."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

from image_fixture import ROOT, app_xml, package_xml, write

sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import odis  # noqa: E402


def make_image(root, langs, setup_locales=("cs-CZ", "de-DE", "en-US", "es-ES"), *, update=False):
    pkgs = [("Inventor", "x64/Inventor/pkg.inventor.xml", "required")]
    write(root, "x64/Inventor/pkg.inventor.xml", package_xml("Inventor", "msi", "inventor.msi"))
    write(root, "x64/Inventor/inventor.msi", b"")
    for lang in langs:
        rel = "x64/%s/InvPrivateLoc/pkg.invprivateloc.xml" % lang
        pkgs.append(("InvPrivateLoc", rel, "required"))
        write(root, rel, package_xml("Inventor Private Localization %s" % lang, "msi", "loc.msi"))
        write(root, "x64/%s/InvPrivateLoc/loc.msi" % lang, b"")
    # setup screens exist for many languages in every download - not packages
    for loc in setup_locales:
        write(root, "SetupRes/locale/%s/inventor.xml" % loc, "<x/>")
    manifest = app_xml("Inventor", pkgs)
    if update:
        write(root, "setup.xml", manifest.replace("Application", "Bundle"))
    else:
        write(root, "manifest/app.inventor.xml", manifest)
    return root


class InstallLanguage(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-lang-")
        self.addCleanup(tmp.cleanup)
        self.tmp = Path(tmp.name)

    def image(self, name, langs):
        return str(make_image(self.tmp / name, langs))

    def update(self, langs, remembered=None):
        prefix = self.tmp / "prefix"
        write(prefix, ".odis-install-state.json", '{"x64/Inventor/pkg.inventor.xml": "done"}')
        if remembered is not None:
            write(prefix, ".odis-language", remembered + "\n")
        return str(make_image(self.tmp / "update", langs, update=True))

    def test_spanish_download(self):
        img = self.image("es", ["es-ES"])
        self.assertEqual(odis.image_languages(img), ["es-ES"])
        self.assertEqual(odis.choose_language(odis.image_languages(img)), "es-ES")
        steps, skipped, _ = odis.plan(odis.Image(img), ["inventor"], "es-ES")
        self.assertIn("Inventor Private Localization es-ES", [s["display"] for s in steps])
        # what happened in #53: the old en-US default skipped it
        steps, skipped, _ = odis.plan(odis.Image(img), ["inventor"], "en-US")
        self.assertIn(("InvPrivateLoc", "language es-ES"), skipped)

    def test_english_download(self):
        img = self.image("en", ["en-US"])
        self.assertEqual(odis.choose_language(odis.image_languages(img)), "en-US")

    def test_no_language_packages_is_english(self):
        img = self.image("none", [])
        self.assertEqual(odis.image_languages(img), [])
        self.assertEqual(odis.choose_language([]), "en-US")

    def test_several_languages_need_a_choice(self):
        self.assertIsNone(odis.choose_language(["de-DE", "es-ES"]))

    def run_installer(self, img, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "install-from-image.py"), img,
                               "--prefix", str(self.tmp / "prefix"), "--dry-run", *args],
                              capture_output=True, text=True, timeout=120,
                              env={"PATH": "/usr/bin:/bin", "HOME": str(self.tmp),
                                   "INV_LOGDIR": str(self.tmp / "logs")})

    def test_installer_uses_the_downloads_language(self):
        r = self.run_installer(self.image("es2", ["es-ES"]))
        self.assertIn("language: es-ES (from the download)", r.stdout + r.stderr)

    def test_supported_explicit_language(self):
        r = self.run_installer(self.image("multi", ["en-US", "es-ES"]), "--lang", "es-ES")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("Inventor Private Localization es-ES", r.stdout)

    def test_product_rejects_an_explicit_language_with_no_packages(self):
        for langs, available in ((["es-ES"], "es-ES"), (["en-US", "es-ES"], "en-US, es-ES"), ([], "en-US")):
            with self.subTest(langs=langs):
                r = self.run_installer(self.image(available, langs), "--lang", "de-DE")
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"the download has language packages for {available} - not for de-DE", r.stderr)

    def test_product_with_several_languages_requires_a_choice(self):
        write(self.tmp / "prefix", ".odis-language", "es-ES\n")
        for first in ("de-DE", "en-US"):
            with self.subTest(first=first):
                r = self.run_installer(self.image(first, [first, "es-ES"]))
                self.assertEqual(r.returncode, 1)
                self.assertIn(f"the download has language packages for {first}, es-ES - say which one: --lang",
                              r.stderr)

    def test_update_with_several_languages_uses_the_installed_one(self):
        r = self.run_installer(self.update(["en-US", "es-ES"], remembered="es-ES"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("language: es-ES (the installed product's)", r.stdout)

    def test_update_falls_back_to_english_if_remembered_language_is_unavailable(self):
        r = self.run_installer(self.update(["en-US", "es-ES"], remembered="de-DE"))
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("language: en-US (default; the download has en-US, es-ES)", r.stdout)

    def test_update_rejects_explicit_language_absent_from_its_own_packages(self):
        r = self.run_installer(self.update(["en-US", "es-ES"], remembered="de-DE"), "--lang", "de-DE")
        self.assertEqual(r.returncode, 1)
        self.assertIn("the download has language packages for en-US, es-ES - not for de-DE", r.stderr)

    def test_update_without_language_packages_accepts_explicit_language(self):
        r = self.run_installer(self.update([]), "--lang", "de-DE")
        self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()

"""Portable golden plans and release diffs from synthetic ODIS manifests."""

import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import image_fixture as fx


class GoldenPlan(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.image = self.root / "private-home" / "download"
        self.baseline = self.root / "reference.txt"
        self.packages = [("core", "pkg.core.xml", ""),
                         ("UpdaterAlias", "pkg.updater.xml", ""),
                         ("extra", "pkg.extra.xml", "optional")]
        fx.write(self.image, "manifest/app.inventor.xml", fx.app_xml("Inventor", self.packages))
        fx.write(self.image, "manifest/app.inventor.ui.xml", fx.app_xml("Inventor UI", []))
        fx.write(self.image, "setup.xml",
                 r'<Setup><Properties><Property property="DEST" defaultValue="%INSTALL_DEST%\Inventor 2027\"/>'
                 '</Properties></Setup>')
        self.write_core()
        fx.write(self.image, "pkg.updater.xml", fx.package_xml("Access", "EXE", "AdAccess-installer.exe"))

    def write_core(self, version="31.0.1.1", location="%DEST%"):
        content = fx.package_xml("Inventor", "MSI", "bin/product.msi",
                                 params="PAYLOAD_ARGUMENT=omitted", install_location=location)
        fx.write(self.image, "pkg.core.xml", content.replace("31.0.1.1", version))

    def plan(self, *args):
        return subprocess.run([sys.executable, str(fx.ROOT / "tools/golden-plan.py"),
                               str(self.image), *map(str, args)], capture_output=True, text=True, check=False)

    def test_product_snapshot_has_only_plan_fields(self):
        result = self.plan()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "package\tcore\t31.0.1.1\tC:\\Program Files\\Autodesk\\Inventor 2027\\",
            "skip-app\tinventor.ui\tthe setup's UI description, not an application",
            "skip\tUpdaterAlias\tAutodesk Access (updater app) - install it with --with UpdaterAlias",
            "skip\textra\toptional in inventor",
        ])

    def test_reports_all_changes_with_nonzero_status(self):
        self.baseline.write_text(self.plan().stdout)
        same = self.plan("--check", self.baseline)
        self.assertEqual((same.returncode, same.stdout, same.stderr), (0, "", ""))
        self.write_core(version="31.0.1.2", location=r"C:\Other")
        fx.write(self.image, "pkg.updater.xml", fx.package_xml("ODIS", "EXE", "AdODIS-installer.exe"))
        changed = self.plan("--check", self.baseline)
        self.assertEqual(changed.returncode, 1, changed.stderr)
        for text in ("--- golden", "+++ current", "-package\tcore\t31.0.1.1",
                     "+package\tcore\t31.0.1.2\tC:\\Other", "-skip\tUpdaterAlias\tAutodesk Access",
                     "+skip\tUpdaterAlias\tAutodesk installer (ODIS)"):
            self.assertIn(text, changed.stdout)
        self.assertNotIn(str(self.root), changed.stdout)

    def test_update_bundle_snapshot(self):
        self.image = self.root / "update"
        bundle = fx.app_xml("Update", self.packages[:2]).replace("Application", "Bundle")
        fx.write(self.image, "setup.xml", bundle)
        fx.write(self.image, "pkg.core.xml", fx.package_xml("Core patch", "MSP", "patch.msp"))
        fx.write(self.image, "pkg.updater.xml", fx.package_xml("Access", "EXE", "AdAccess-installer.exe"))
        result = self.plan()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(), [
            "package\tcore\t31.0.1.1\t",
            "skip\tUpdaterAlias\tAutodesk Access (updater app)",
        ])

    def test_rejects_personal_paths_without_printing_them(self):
        self.write_core(location=r"C:\Users\private-name\Inventor")
        result = self.plan()
        self.assertEqual(result.returncode, 2)
        self.assertEqual(result.stdout, "")
        self.assertIn("nonportable INSTALLDIR", result.stderr)
        self.assertNotIn("private-name", result.stderr)
        self.write_core()
        self.baseline.write_text("package\tcore\t31.0.1.1\t/home/private-name\n")
        result = self.plan("--check", self.baseline)
        self.assertEqual(result.returncode, 2)
        self.assertNotIn("private-name", result.stdout + result.stderr)

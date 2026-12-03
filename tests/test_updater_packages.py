"""The default plan leaves out Autodesk Access and the ODIS installer."""

import tempfile
import unittest
from pathlib import Path

import image_fixture as fx


class UpdaterPackages(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory(prefix="autodesk-updaters-")
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        fx.write(root, "manifest/app.acad.en-US.xml", fx.app_xml("AutoCAD 2027", [
            ("AcadCore", "x64/acad/pkg.core.xml", ""),
            ("AdAccess", "x64/Access/pkg.access.xml", ""),
        ]))
        fx.write(root, "x64/acad/pkg.core.xml", fx.package_xml(
            "AutoCAD", "MSI", "x64/acad/acad.msi", deps=[
                ("AdODIS", "ODIS/pkg.installer.xml"),
                ("Licensing", "ODIS/pkg.licensing.xml"),
            ]))
        fx.write(root, "x64/Access/pkg.access.xml", fx.package_xml(
            "Autodesk Access", "EXE", r"x64\Access\ADACCESS-Installer.EXE"))
        fx.write(root, "ODIS/pkg.installer.xml", fx.package_xml(
            "Autodesk Installer", "EXE", "ODIS/AdODIS-installer.exe"))
        fx.write(root, "ODIS/pkg.licensing.xml", fx.package_xml(
            "Autodesk Licensing", "EXE", "ODIS/AdskLicensing-installer.exe"))
        self.odis = fx.load_installer().odis
        self.image = self.odis.Image(str(root))
        fx.write(root, "setup.xml",
                 fx.app_xml("AutoCAD update", [
                     ("AcadCore", "x64/acad/pkg.core.xml", ""),
                     ("AdAccess", "x64/Access/pkg.access.xml", ""),
                 ]).replace("Application", "Bundle"))

    def test_skip_updaters_by_payload_name(self):
        steps, skipped, missing = self.odis.plan(self.image, ["acad.en-US"])
        self.assertEqual([step["name"] for step in steps], ["Licensing", "AcadCore"])
        self.assertEqual(skipped, [
            ("AdODIS", "Autodesk installer (ODIS) itself - install it with --with AdODIS"),
            ("AdAccess", self.odis.SKIP["access"] + " - install it with --with AdAccess"),
        ])
        self.assertEqual(missing, [])

    def test_skip_canonical_names_even_without_manifests(self):
        for name in ("Access", "ODIS", "ACC_Connector", "AccessConnector"):
            with self.subTest(name=name):
                fx.write(self.image.root, "manifest/app.canonical.xml",
                         fx.app_xml("Canonical name", [(name, "missing.xml", "")]))
                steps, skipped, missing = self.odis.plan(self.image, ["canonical"])
                self.assertEqual(steps, [])
                self.assertEqual([package for package, _ in skipped], [name])
                self.assertEqual(missing, [])

    def test_update_bundle_skips_the_same_installers(self):
        steps, skipped, missing = self.odis.plan_bundle(self.image, "setup.xml")
        self.assertEqual([step["name"] for step in steps], ["Licensing", "AcadCore"])
        self.assertEqual(skipped, [
            ("AdODIS", "Autodesk installer (ODIS) itself"),
            ("AdAccess", self.odis.SKIP["access"]),
        ])
        self.assertEqual(missing, [])

    def test_explicit_package_selection(self):
        steps, skipped, _ = self.odis.plan(self.image, ["acad.en-US"], extra=["adaccess", "adodis"])
        self.assertEqual([step["name"] for step in steps], ["AdODIS", "Licensing", "AcadCore", "AdAccess"])
        self.assertEqual(skipped, [])

    def test_include_all(self):
        steps, skipped, _ = self.odis.plan(self.image, ["acad.en-US"], include_all=True)
        self.assertEqual([step["name"] for step in steps], ["AdODIS", "Licensing", "AcadCore", "AdAccess"])
        self.assertEqual(skipped, [])

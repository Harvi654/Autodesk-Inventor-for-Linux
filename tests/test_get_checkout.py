"""Existing checkout selection in get.sh, using local Git repositories."""

import os
from pathlib import Path
import subprocess
import tempfile
import unittest

from image_fixture import ROOT, write
from shell_fixture import shell_script


class GetCheckout(unittest.TestCase):
    def setUp(self):
        if os.geteuid() == 0:
            self.skipTest("get.sh refuses to run as root")
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        home = Path(work.name)
        self.checkout = home / "inventor-on-linux"
        self.called = home / "updated"
        self.env = {k: v for k, v in os.environ.items()
                    if not k.startswith(("INV_", "GIT_", "XDG_")) and k not in ("DISPLAY", "WAYLAND_DISPLAY")}
        self.env.update(HOME=str(home), UPDATE_CALLED=str(self.called), GIT_CONFIG_NOSYSTEM="1")
        subprocess.run(["git", "init", "-q", str(self.checkout)], env=self.env, check=True)
        write(self.checkout, "scripts/update-project.sh",
              shell_script('#!/bin/bash\n: > "$UPDATE_CALLED"\n'))

    def run_get(self, origin=None):
        if origin is not None:
            subprocess.run(["git", "-C", str(self.checkout), "config", "remote.origin.url", origin],
                           env=self.env, check=True)
        return subprocess.run(["bash", str(ROOT / "get.sh")], env=self.env,
                              capture_output=True, text=True, timeout=30)

    def test_refuses_a_foreign_checkout_without_running_its_script(self):
        origin = "https://github.com/other/Autodesk-Inventor-for-Linux.git"
        result = self.run_get(origin)
        self.assertNotEqual(result.returncode, 0)
        self.assertIn(f"{self.checkout} is a git checkout of {origin}, not of this project - move it away or set INV_DIR",
                      result.stderr)
        self.assertFalse(self.called.exists())

    def test_refuses_a_checkout_without_an_origin(self):
        result = self.run_get()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("is a git checkout of (no origin), not of this project", result.stderr)
        self.assertFalse(self.called.exists())

    def test_accepts_project_url_forms(self):
        for origin in (
            "https://GitHub.com/HARVI654/Autodesk-Inventor-for-Linux.GIT",
            "https://github.com/Harvi654/Autodesk-Inventor-for-Linux",
            "git@github.com:Harvi654/Autodesk-Inventor-for-Linux.git",
            "ssh://git@github.com/Harvi654/Autodesk-Inventor-for-Linux.git",
            "https://GitHub.com/HARVI654/Inventor-on-Linux.GIT",
            "https://github.com/Harvi654/inventor-on-linux",
            "git@GitHub.com:HARVI654/Inventor-on-Linux.GIT",
            "git@github.com:Harvi654/inventor-on-linux",
            "ssh://git@GitHub.com/HARVI654/Inventor-on-Linux.GIT",
            "ssh://git@github.com/Harvi654/inventor-on-linux",
        ):
            with self.subTest(origin=origin):
                result = self.run_get(origin)
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertTrue(self.called.exists())
                self.called.unlink()

"""A first install stopped while the prefix is being made (Ctrl+C, a failed
wineboot) can be run again: the prefix is marked as this installer's before
Wine makes it (maintainer, 2026-12-04: after Ctrl+C in step 5/8 install.sh
refused the prefix as "not made by this installer")."""
import json
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

from image_fixture import ROOT, installer, write


class StoppedInstall(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-stopped-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.prefix = self.root / "prefix"
        self.image = self.root / "image"
        write(self.image, "manifest/app.inventor.xml", "<x/>")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        # wineboot makes drive_c and is then stopped, as by Ctrl+C
        (self.bin / "wineboot").write_text('#!/bin/sh\nmkdir -p "$WINEPREFIX/drive_c"\nexit 130\n')
        (self.bin / "wineboot").chmod(0o755)
        self.old_path = os.environ["PATH"]
        os.environ["PATH"] = "%s:%s" % (self.bin, self.old_path)
        self.addCleanup(os.environ.__setitem__, "PATH", self.old_path)

    def stop_while_making_the_prefix(self):
        _, inst = installer(self.image, self.prefix, self.root / "logs", dry_run=False)
        with self.assertRaises(subprocess.CalledProcessError):
            inst.prepare()
        return inst

    def test_prefix_is_marked_before_wine_makes_it(self):
        inst = self.stop_while_making_the_prefix()
        self.assertTrue((self.prefix / "drive_c").is_dir())
        state = json.loads((self.prefix / ".odis-install-state.json").read_text())
        self.assertEqual(list(state), ["prefix:created"])
        self.assertFalse(inst.product_steps_done())

    def test_install_sh_takes_the_stopped_prefix_again(self):
        self.stop_while_making_the_prefix()
        # the same test install.sh makes before anything else
        r = subprocess.run(["bash", "-c", '[ -d "$1/drive_c" ] && [ ! -f "$1/.odis-install-state.json" ] '
                            '&& echo refused || echo taken', "t", str(self.prefix)],
                           capture_output=True, text=True)
        self.assertEqual(r.stdout.strip(), "taken")
        text = (ROOT / "scripts" / "install.sh").read_text()
        self.assertIn('if [ -d "$PREFIX/drive_c" ] && [ ! -f "$PREFIX/.odis-install-state.json" ]; then', text)

    def test_an_update_still_needs_the_product(self):
        inst = self.stop_while_making_the_prefix()
        self.assertFalse(inst.product_steps_done())
        inst.mark_done("app:inventor:InvCore")
        self.assertTrue(inst.product_steps_done())

    def test_existing_state_is_not_touched(self):
        self.prefix.mkdir()
        (self.prefix / ".odis-install-state.json").write_text('{"a": "1"}')
        self.stop_while_making_the_prefix()
        self.assertEqual(json.loads((self.prefix / ".odis-install-state.json").read_text()), {"a": "1"})


if __name__ == "__main__":
    unittest.main()

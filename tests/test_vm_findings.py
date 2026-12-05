"""Findings of the maintainer's VM test (2026-12-05): a system without a
Vulkan device (Inventor's windows stay white) and a file manager from
Flatpak (it does not see the registered icons). Fake vulkaninfo and flatpak."""
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from shell_fixture import fixture_path, shell_script

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts" / "lib"))
import requirements  # noqa: E402


def fake_run(output):
    def run(argv, **kw):
        return subprocess.CompletedProcess(argv, 0, stdout=output, stderr="")
    return run


GPU = """Devices:
========
GPU0:
\tapiVersion         = 1.4.318
\tdeviceType         = PHYSICAL_DEVICE_TYPE_DISCRETE_GPU
\tdeviceName         = AMD Radeon RX 9060 XT (RADV GFX1200)
GPU1:
\tdeviceType         = PHYSICAL_DEVICE_TYPE_CPU
\tdeviceName         = llvmpipe (LLVM 21.1.5, 256 bits)
"""
SOFT = """GPU0:
\tdeviceName         = llvmpipe (LLVM 21.1.5, 256 bits)
\tdeviceType         = PHYSICAL_DEVICE_TYPE_CPU
"""


class Vulkan(unittest.TestCase):
    def test_a_gpu(self):
        level, text = requirements.vulkan_check(fake_run(GPU))
        self.assertEqual(level, "ok")
        self.assertIn("AMD Radeon RX 9060 XT", text)

    def test_only_software(self):
        level, text = requirements.vulkan_check(fake_run(SOFT))
        self.assertEqual(level, "warn")
        self.assertIn("very slowly", text)

    def test_no_device(self):
        level, text = requirements.vulkan_check(fake_run("ERROR: vkEnumeratePhysicalDevices failed\n"))
        self.assertEqual(level, "bad")
        self.assertIn("vulkan-swrast", text)
        self.assertIn("stay white", text)

    def test_no_vulkaninfo(self):
        def run(argv, **kw):
            raise FileNotFoundError(argv[0])
        self.assertEqual(requirements.vulkan_check(run)[0], "unknown")

    def test_install_sh_and_gui_use_it(self):
        self.assertIn("inv_requirements vulkan", (ROOT / "scripts" / "install.sh").read_text())
        self.assertIn("requirements.vulkan_check()", (ROOT / "scripts" / "gui" / "installer.py").read_text())


class FlatpakFileManager(unittest.TestCase):
    def test_hint_for_a_flatpak_dolphin(self):
        text = (ROOT / "scripts" / "install-desktop-integration.sh").read_text()
        block = text[text.index("if command -v flatpak"):]
        block = block[:block.index("\nfi\n") + 4]
        with tempfile.TemporaryDirectory() as tmp:
            b = Path(tmp)
            (b / "flatpak").write_text(shell_script(
                '#!/bin/sh\n[ "$1" = info ] && [ "$2" = org.kde.dolphin ] && exit 0\nexit 1\n'))
            (b / "flatpak").chmod(0o755)
            r = subprocess.run(["bash", "-c", 'info() { echo "$*"; }\n' + block],
                               env=dict(os.environ, PATH=fixture_path(b)), capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("org.kde.dolphin is a Flatpak", r.stdout)
        self.assertIn("flatpak override --user --filesystem=xdg-data/mime:ro "
                      "--filesystem=xdg-data/icons:ro org.kde.dolphin", r.stdout)
        self.assertNotIn("Nautilus", r.stdout)


if __name__ == "__main__":
    unittest.main()

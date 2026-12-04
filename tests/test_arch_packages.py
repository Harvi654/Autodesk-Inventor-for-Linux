"""Arch: packages are installed only when missing, and the system update
that comes with them needs a yes (external review 2026-11-29, item 2.3).

Fake pacman, sudo and lspci record what would run; nothing is installed."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from shell_fixture import fixture_path, shell_script

ROOT = Path(__file__).resolve().parents[1]

FAKE_PACMAN = shell_script("""#!/bin/bash
case "$1" in
    -T) shift
        for p in "$@"; do grep -qx "$p" "$FAKE_INSTALLED" || echo "$p"; done
        [ -z "$(for p in "$@"; do grep -qx "$p" "$FAKE_INSTALLED" || echo x; done)" ] || exit 127 ;;
    -Qq) cat "$FAKE_INSTALLED" ;;
    *) echo "pacman $*" >> "$FAKE_LOG" ;;
esac
""")
FAKE_SUDO = shell_script("""#!/bin/bash
echo "sudo $*" >> "$FAKE_LOG"
""")
FAKE_LSPCI = shell_script("""#!/bin/bash
echo "00:02.0 VGA compatible controller: Intel Corporation Iris Xe"
""")
FAKE_TOOL = shell_script("""#!/bin/bash
exit 0
""")


class ArchPackages(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-arch-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, text in (("pacman", FAKE_PACMAN), ("sudo", FAKE_SUDO), ("lspci", FAKE_LSPCI),
                           ("vulkaninfo", FAKE_TOOL), ("wine", FAKE_TOOL)):
            (self.bin / name).write_text(text)
            (self.bin / name).chmod(0o755)
        self.installed = self.root / "installed"
        self.log = self.root / "log"
        self.drm = self.root / "drm"

    def run_phase0(self, installed=(), gui=False, distro="arch"):
        self.installed.write_text("".join(p + "\n" for p in installed))
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=str(self.root), PATH=fixture_path(self.bin), INV_DISTRO=distro,
                   INV_DRM_DIR=str(self.drm),
                   FAKE_INSTALLED=str(self.installed),
                   FAKE_LOG=str(self.log), INV_WINE_HOME=str(self.root / "no-winum"),
                   INV_LOGDIR=str(self.root / "logs"))
        if gui:
            env["INV_NONINTERACTIVE"] = "1"
        if os.geteuid() == 0:
            self.skipTest("phase0-setup.sh refuses to run as root")
        return subprocess.run(["bash", str(ROOT / "scripts" / "phase0-setup.sh")], env=env,
                              capture_output=True, text=True, timeout=60)

    def all_packages(self):
        # every package is "missing" with an empty list: the update line names them all
        self.run_phase0()
        line = [l for l in self.log.read_text().splitlines() if "-Syu" in l][0]
        self.log.unlink()
        return line.split("--needed", 1)[1].split()

    def test_runtime_list_only(self):
        # winum brings Wine; no system Wine, no 32-bit or build packages
        pkgs = self.all_packages()
        self.assertIn("vulkan-intel", pkgs)
        for p in pkgs:
            self.assertFalse(p.startswith(("wine", "lib32-")) or p in
                             ("winetricks", "mingw-w64-gcc", "base-devel", "flex", "bison", "vulkan-headers"), p)

    def test_nothing_missing_no_update(self):
        pkgs = self.all_packages()
        r = self.run_phase0(installed=pkgs)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertIn("all packages are installed - the system is not updated", r.stdout + r.stderr)
        self.assertFalse(self.log.exists() and "-Syu" in self.log.read_text())

    def test_only_missing_packages_are_installed(self):
        pkgs = self.all_packages()
        r = self.run_phase0(installed=[p for p in pkgs if p not in ("7zip", "vulkan-intel")])
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(self.log.read_text().split("\n")[0],
                         "sudo pacman -Syu --needed 7zip vulkan-intel")
        self.assertNotIn("--noconfirm", self.log.read_text())

    def test_graphical_installer_does_not_update_on_its_own(self):
        pkgs = self.all_packages()
        r = self.run_phase0(installed=[p for p in pkgs if p != "7zip"], gui=True)
        self.assertNotEqual(r.returncode, 0)
        out = r.stdout + r.stderr
        self.assertIn("sudo pacman -Syu --needed 7zip", out)
        self.assertFalse(self.log.exists())

    def drm_only(self, *vendors):
        # A shell reports status 127 when lspci is unavailable. Use a stub
        # so the fixture works even on a host that has pciutils installed.
        (self.bin / "lspci").write_text(shell_script("#!/bin/bash\nexit 127\n"))
        for i, vendor in enumerate(vendors):
            path = self.drm / f"card{i}/device/vendor"
            path.parent.mkdir(parents=True)
            path.write_text(vendor + "\n")

    def test_drm_fallback_selects_vulkan_packages_for_each_vendor(self):
        self.drm_only("0x10de", "0x1002", "0x8086")
        packages = self.all_packages()
        for package in ("nvidia-utils", "vulkan-radeon", "vulkan-intel"):
            self.assertIn(package, packages)

    def test_drm_fallback_retains_the_fedora_nvidia_hint(self):
        self.drm_only("0x10de")
        r = self.run_phase0(distro="fedora")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("NVIDIA GPU: install the proprietary driver", r.stderr)

    def test_reports_when_neither_gpu_source_works(self):
        self.drm_only()
        r = self.run_phase0()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("GPU: unknown (lspci and DRM sysfs did not identify a GPU)", r.stderr)


if __name__ == "__main__":
    unittest.main()

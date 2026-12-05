"""INV_APP=vault from a terminal finds the prefix that holds the Vault client.

Maintainer, 2026-12-05: with Inventor 2026 and 2027 installed and nothing
exported, the launcher took 2026 and said the Vault client was not
installed, though it was in ~/.wine-inventor2027.
"""
import os
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAUNCHER = ROOT / "scripts" / "launch-inventor.sh"


def make_prefix(home, year, licensing=True, vault=False):
    c = Path(home) / f".wine-inventor{year}" / "drive_c"
    inv = c / "Program Files" / "Autodesk" / f"Inventor {year}" / "Bin"
    inv.mkdir(parents=True)
    (inv / "Inventor.exe").write_text("")
    if licensing:
        (c / "Program Files (x86)" / "Common Files" / "Autodesk Shared" / "AdskLicensing" / "15.0.0.1").mkdir(parents=True)
    if vault:
        v = c / "Program Files" / "Autodesk" / f"Vault Client {year}" / "Explorer"
        v.mkdir(parents=True)
        (v / "Connectivity.Vault.exe").write_text("")


class VaultLaunch(unittest.TestCase):
    def run_launcher(self, home, **extra):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "WINE"))}
        env.update(HOME=home, USER="tester", INV_APP="vault", XDG_CONFIG_HOME=str(Path(home) / ".config"),
                   INV_LOGDIR=str(Path(home) / "logs"), **extra)
        return subprocess.run(["bash", str(LAUNCHER)], env=env, capture_output=True, text=True, timeout=60)

    def test_finds_vault_in_the_other_release(self):
        with tempfile.TemporaryDirectory() as home:
            make_prefix(home, 2026)
            # no licensing folder in 2027: the second run stops right after
            # choosing it, before anything would start Wine
            make_prefix(home, 2027, licensing=False, vault=True)
            r = self.run_launcher(home)
            out = r.stdout + r.stderr
            self.assertIn("Vault client found with Inventor 2027", out)
            self.assertIn("AdskLicensing not found", out)
            self.assertNotEqual(r.returncode, 0)

    def test_given_release_is_kept(self):
        with tempfile.TemporaryDirectory() as home:
            make_prefix(home, 2026)
            make_prefix(home, 2027, licensing=False, vault=True)
            r = self.run_launcher(home, INV_YEAR="2026")
            out = r.stdout + r.stderr
            self.assertNotIn("Vault client found", out)
            self.assertIn("Vault client not installed in", out)
            self.assertIn("export INV_YEAR=<year>", out)


if __name__ == "__main__":
    unittest.main()

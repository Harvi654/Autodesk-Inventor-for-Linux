"""Product profiles (scripts/profiles/*.json, scripts/lib/profile.py) and the
graphics step that follows them (cfg_graphics). Inventor's prefix must get
exactly what it got before profiles existed."""
import json
import os
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PROFILE_PY = ROOT / "scripts" / "lib" / "profile.py"
GOOD = {"schema": 1, "product": "x", "name": "X",
        "graphics": {"dxvk": True, "vkd3d_proton": True, "d3dcompiler_47": "native"}}


def run_profile(*args, profiles=None):
    env = dict(os.environ)
    if profiles:
        env["INV_PROFILES_DIR"] = str(profiles)
    return subprocess.run(["python3", "-I", str(PROFILE_PY)] + list(args), env=env,
                          capture_output=True, text=True)


class ProfileFiles(unittest.TestCase):
    def test_shipped_profiles_are_valid(self):
        r = run_profile("check")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(r.stdout.split(), ["ok", "autocad", "ok", "inventor", "ok", "revit"])

    def test_graphics_per_product(self):
        expect = {"inventor": ("1", "1", "native"),
                  "autocad": ("0", "0", "native,builtin"),
                  "revit": ("0", "0", "native,builtin")}
        for product, (dxvk, vkd3d, comp) in expect.items():
            r = subprocess.run(["bash", "-c", 'eval "$(python3 -I "$1" shell "$2")"; '
                                'echo "$PROFILE_PRODUCT|$PROFILE_DXVK|$PROFILE_VKD3D|$PROFILE_D3DCOMPILER"',
                                "t", str(PROFILE_PY), product], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(r.stdout.strip(), "|".join((product, dxvk, vkd3d, comp)))


class Validation(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)

    def bad(self, change, message):
        data = json.loads(json.dumps(GOOD))
        change(data)
        (self.dir / "x.json").write_text(json.dumps(data))
        r = run_profile("shell", "x", profiles=self.dir)
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn(message, r.stderr)

    def test_good_one_loads(self):
        (self.dir / "x.json").write_text(json.dumps(GOOD))
        self.assertEqual(run_profile("shell", "x", profiles=self.dir).returncode, 0)

    def test_errors_are_named(self):
        self.bad(lambda d: d.update(schema=2), "schema must be 1")
        self.bad(lambda d: d.update(product="y"), "product must be 'x'")
        self.bad(lambda d: d["graphics"].update(dxvk=False), "vkd3d_proton needs dxvk")
        self.bad(lambda d: d["graphics"].update(d3dcompiler_47="builtin"), "d3dcompiler_47: one of")
        self.bad(lambda d: d["graphics"].update(dxvk="yes"), "true or false")
        self.bad(lambda d: d.update(extra=1), "unknown keys: extra")

    def test_missing_and_odd_names(self):
        r = run_profile("shell", "nothere", profiles=self.dir)
        self.assertEqual(r.returncode, 1)
        self.assertIn("no profile for 'nothere'", r.stderr)
        r = run_profile("shell", "../etc/passwd", profiles=self.dir)
        self.assertEqual(r.returncode, 1)
        self.assertIn("not a product name", r.stderr)


class GraphicsStep(unittest.TestCase):
    """cfg_graphics and install_dxvk with Wine and the downloads stubbed:
    the registry writes and steps are compared, not real DLLs."""

    def run_sh(self, script, product=None, dxvk="none"):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "PROFILE_"))}
        env.update(HOME=tmp, USER="tester", INV_PREFIX=os.path.join(tmp, "prefix"), INV_YEAR="2027",
                   INV_DXVK=dxvk)
        if product:
            env["INV_PRODUCT"] = product
        r = subprocess.run(["bash", "-c", 'source scripts/lib/common.sh >/dev/null; source scripts/lib/configure.sh; '
                            'wine_q(){ echo "WINE $*"; }; install_vkd3d(){ echo "VKD3D"; }; ' + script],
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return [l for l in r.stdout.splitlines() if l.startswith(("WINE", "VKD3D", "DXVK"))]

    def test_inventor_install_dxvk_unchanged(self):
        # INV_DXVK=none: no download; the override 0001 has always written
        self.assertEqual(self.run_sh("install_dxvk"),
                         [r"WINE reg add HKCU\Software\Wine\DllOverrides /v d3dcompiler_47 /t REG_SZ /d native /f"])

    def test_inventor_profile_same_as_base_migration(self):
        lines = self.run_sh("cfg_graphics", product="inventor")
        self.assertEqual(lines, [r"WINE reg add HKCU\Software\Wine\DllOverrides /v d3dcompiler_47 /t REG_SZ /d native /f",
                                 "VKD3D"])
        mig = (ROOT / "scripts" / "lib" / "migrations" / "0001-base-setup.sh").read_text()
        self.assertIn("    install_dxvk\n    install_vkd3d\n", mig)

    def test_inventor_pinned_dxvk_overrides(self):
        # the pinned path with the download and copy stubbed: the same five
        # DXVK overrides as before, then d3dcompiler_47 native
        lines = self.run_sh('curl(){ :; }; sha256sum(){ :; }; tar(){ mkdir -p "$4/dxvk-$DXVK_VER/x64" "$4/dxvk-$DXVK_VER/x32"; '
                            'for d in "${DXVK_DLLS[@]}"; do : > "$4/dxvk-$DXVK_VER/x64/$d.dll"; done; }; '
                            'mkdir -p "$DOWNLOAD_DIR" "$P_C/windows/system32"; : > "$DOWNLOAD_DIR/dxvk-$DXVK_VER.tar.gz"; '
                            'install_dxvk', dxvk="pinned")
        self.assertEqual([l.split(" /v ")[1].split()[0] + "=" + l.split(" /d ")[1].split()[0] for l in lines],
                         ["dxgi=native", "d3d8=native", "d3d9=native", "d3d10core=native", "d3d11=native",
                          "d3dcompiler_47=native"])

    def test_autocad_and_revit_get_wines_own_direct3d(self):
        for product in ("autocad", "revit"):
            lines = self.run_sh("cfg_graphics", product=product, dxvk="pinned")
            self.assertNotIn("VKD3D", lines, product)
            deleted = [l.split(" /v ")[1].split()[0] for l in lines if " reg delete " in l]
            self.assertEqual(deleted, ["dxgi", "d3d8", "d3d9", "d3d10core", "d3d11", "d3d12", "d3d12core"], product)
            self.assertIn(r"WINE reg add HKCU\Software\Wine\DllOverrides /v d3dcompiler_47 /t REG_SZ /d native,builtin /f",
                          lines, product)

    def test_unknown_product_stops(self):
        tmp = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, tmp)
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=tmp, USER="tester", INV_PREFIX=os.path.join(tmp, "p"), INV_PRODUCT="solidworks")
        r = subprocess.run(["bash", "-c", "source scripts/lib/common.sh >/dev/null; source scripts/lib/configure.sh; "
                            "cfg_graphics"], cwd=str(ROOT), env=env, capture_output=True, text=True)
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("no usable product profile for INV_PRODUCT=solidworks", r.stderr)


if __name__ == "__main__":
    unittest.main()

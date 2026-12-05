"""Create Installer as the installer's input (scripts/lib/create_installer.py).

A fake Wine plays Autodesk's tool the way it behaved when measured on
2026-12-04: the self-extractor returns at once and the tool goes on in the
background; it creates the image folder at its start; an interrupted run
leaves it half full with a staging folder; the next run writes
"<name> (1)". A fake 7z lists the self-extractor's contents. No Autodesk
files."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from image_fixture import ROOT, app_xml, package_xml, write
from shell_fixture import fixture_path, shell_script

LIB = ROOT / "scripts" / "lib"
CI = LIB / "create_installer.py"
NAME = "Inventor Professional 2027 - (EN)"

APP = app_xml("Autodesk Inventor Professional 2027", [("InvCore", "x64/InvCore/pkg.invcore.xml", "core")])
PKG = package_xml("Inventor Core 2027", "MSI", "x64/InvCore/InvCore.msi")

FAKE_WINE = r"""#!/bin/bash
echo "wine $*" >> "$FAKE_CALLS"
user="${USER:-tester}"
case "$1" in
    wineboot)
        mkdir -p "$WINEPREFIX/drive_c/users/$user"
        ln -sfn "$HOME/Downloads" "$WINEPREFIX/drive_c/users/$user/Downloads"
        exit 0 ;;
    *.exe)
        logdir="$WINEPREFIX/drive_c/${6#C:\\}"
        out="$WINEPREFIX/drive_c/users/$user/Downloads/Autodesk"
        mode="$(cat "$FAKE_MODE")"
        (
            mkdir -p "$out" "$logdir" "$WINEPREFIX/drive_c/Autodesk/WI/1"
            echo "session" > "$WINEPREFIX/drive_c/Autodesk/WI/1/pkg.x.info"
            d="$out/$NAME"; n=1
            while [ -e "$d" ]; do d="$out/$NAME ($n)"; n=$((n + 1)); done
            mkdir -p "$d/image/INVPROSA_2027_en-US"
            sleep 0.3
            case "$mode" in
                half) echo "[info] Progress: 30" > "$logdir/AdOdisDeployTool.log"; exit 0 ;;
                fail) echo "[error] Download failed: https://example.invalid/x?token=1" > "$logdir/AdOdisDeployTool.log"; exit 0 ;;
            esac
            rm -rf "$d/image"
            mkdir -p "$d/manifest" "$d/x64/InvCore"
            echo '<Setup/>' > "$d/setup.xml"
            printf '%s' "$APP" > "$d/manifest/app.inventor.xml"
            [ "$mode" = nopkg ] || printf '%s' "$PKG" > "$d/x64/InvCore/pkg.invcore.xml"
            if [ "$mode" = vault ]; then
                rm -rf "$d"; d="$out/Vault Basic 2027 (Client) - (EN)"
                mkdir -p "$d/manifest" "$d/x64/InvCore"
                echo '<Setup/>' > "$d/setup.xml"
                printf '%s' "$APP" > "$d/manifest/app.vbc.xml"
                printf '%s' "$PKG" > "$d/x64/InvCore/pkg.invcore.xml"
            fi
            if [ "$mode" = two ]; then
                o="$WINEPREFIX/drive_c/users/Default/Downloads/Autodesk/Autodesk Inventor Nastran 2027 - (EN)"
                mkdir -p "$o/manifest" "$o/x64/InvCore"
                echo '<Setup/>' > "$o/setup.xml"
                printf '%s' "$APP" > "$o/manifest/app.nastran.xml"
                printf '%s' "$PKG" > "$o/x64/InvCore/pkg.invcore.xml"
            fi
            echo "[info] The deployment image is created successfully" > "$logdir/AdOdisDeployTool.log"
        ) > /dev/null 2>&1 &
        echo $! > "$WINEPREFIX/bg.pid"
        exit 0 ;;
esac
exit 0
"""

FAKE_WINESERVER = r"""#!/bin/bash
echo "wineserver $*" >> "$FAKE_CALLS"
if [ "$1" = -k ] && [ -f "$WINEPREFIX/bg.pid" ]; then
    kill "$(cat "$WINEPREFIX/bg.pid")" 2>/dev/null
fi
if [ "$1" = -w ] && [ -f "$WINEPREFIX/bg.pid" ]; then
    while kill -0 "$(cat "$WINEPREFIX/bg.pid")" 2>/dev/null; do sleep 0.05; done
fi
exit 0
"""

FAKE_7Z = r"""#!/bin/bash
[ "$1" = l ] || exit 2
case "$(cat "${@: -1}")" in
    ci) printf '%s\n' "2026-11-01 10:00:00 ....A   2000000   900000  AdOdisDeployTool.exe" \
                      "2026-11-01 10:00:00 ....A      4000           collection.xml" ;;
    *)  printf '%s\n' "2026-11-01 10:00:00 ....A      1000      500  setup.exe" ;;
esac
"""


class CreateInstaller(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-ci-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        (self.home / "Downloads").mkdir(parents=True)
        (self.home / "Downloads" / "mine.txt").write_text("the user's own file")
        self.bin = self.root / "bin"
        self.bin.mkdir()
        for name, text in (("wine", FAKE_WINE), ("wineserver", FAKE_WINESERVER), ("7z", FAKE_7Z)):
            (self.bin / name).write_text(shell_script(text))
            (self.bin / name).chmod(0o755)
        self.calls = self.root / "calls.log"
        self.mode = self.root / "mode"
        self.mode.write_text("ok")
        self.exe = self.home / "Downloads" / "Create_Installer_INVPROSA_2027_2_English_WIN64.exe"
        self.exe.write_text("ci")
        self.work = self.root / "cache" / "Create_Installer_INVPROSA_2027_2_English_WIN64"

    def env(self):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "WINE"))}
        env.update(HOME=str(self.home), USER="tester", PATH=fixture_path(self.bin), FAKE_CALLS=str(self.calls),
                   FAKE_MODE=str(self.mode), NAME=NAME, APP=APP, PKG=PKG)
        return env

    def ci(self, *args):
        return subprocess.run([sys.executable, "-I", str(CI)] + [str(a) for a in args], env=self.env(),
                              capture_output=True, text=True, timeout=60)

    def make(self):
        return self.ci("make", self.exe, self.work)

    # --- recognising the download ----------------------------------------
    def test_recognised_by_name_and_contents(self):
        self.assertEqual(self.ci("is", self.exe).returncode, 0)
        other = self.home / "Downloads" / "Inventor_2027.2_Update.exe"
        other.write_text("ci")
        self.assertEqual(self.ci("is", other).returncode, 1, "a name that is not a Create Installer")
        fake = self.home / "Downloads" / "Create_Installer_Something.exe"
        fake.write_text("not ci")
        self.assertEqual(self.ci("is", fake).returncode, 1, "no AdOdisDeployTool.exe inside")

    # --- a whole run -------------------------------------------------------
    def test_image_is_made_and_the_prefix_removed(self):
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        image = self.work / "image"
        self.assertEqual(r.stdout.strip(), str(image))
        self.assertTrue((image / "setup.xml").is_file())
        self.assertFalse((self.work / "prefix").exists(), "the prefix with the .info files stays")
        mark = json.loads((self.work / ".complete").read_text())
        self.assertEqual(mark["name"], self.exe.name)
        calls = self.calls.read_text()
        self.assertIn("-q -l 2 -p C:\\odis-", calls)
        self.assertIn("wineserver -w", calls.split("Create_Installer_")[-1], "waits after the self-extractor")
        # the prefix's Downloads was a link to the user's own folder: not touched
        self.assertEqual(sorted(p.name for p in (self.home / "Downloads").iterdir()), sorted(["mine.txt", self.exe.name]))

    def test_made_once_per_download(self):
        self.assertEqual(self.make().returncode, 0)
        n = self.calls.read_text().count("Create_Installer_")
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("image made earlier from this download", r.stderr)
        self.assertEqual(self.calls.read_text().count("Create_Installer_"), n)
        # another download under the same name: made again, the old image kept aside
        self.exe.write_text("ci")
        os.utime(self.exe, (1, 1))
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(self.calls.read_text().count("Create_Installer_"), n + 1)
        self.assertEqual(len(list((self.work / "incomplete").iterdir())), 1)

    def test_interrupted_run_goes_on_and_the_half_image_is_kept_aside(self):
        self.mode.write_text("half")
        r = self.make()
        self.assertEqual(r.returncode, 1, r.stdout)
        self.assertIn("did not finish the image", r.stderr)
        self.assertIn("run the same command again", r.stderr)
        self.assertTrue((self.work / "prefix" / "drive_c" / "Autodesk" / "WI").is_dir(), "download cache kept")
        self.assertFalse((self.work / ".complete").exists())
        self.mode.write_text("ok")
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.work / "image" / "setup.xml").is_file())
        kept = list((self.work / "incomplete").iterdir())
        self.assertEqual(len(kept), 1)
        self.assertTrue(kept[0].name.startswith(NAME + "-"), kept[0].name)
        self.assertTrue((kept[0] / "image").is_dir(), "the half image as the tool left it")

    def test_a_tool_left_running_by_ctrl_c_is_stopped_first(self):
        # Ctrl+C stops the script, not Autodesk's tool in the background:
        # the next run stops it before starting its own (two tools would
        # build two images)
        prefix = self.work / "prefix"
        (prefix / "drive_c" / "users" / "tester" / "Downloads" / "Autodesk").mkdir(parents=True)
        # not a child of this test (a zombie would look alive to kill -0)
        pid = int(subprocess.run(["sh", "-c", "sleep 30 >/dev/null 2>&1 & echo $!"],
                                 capture_output=True, text=True).stdout)
        self.addCleanup(lambda: subprocess.run(["kill", str(pid)], stderr=subprocess.DEVNULL))
        (prefix / "bg.pid").write_text(str(pid))
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotEqual(subprocess.run(["kill", "-0", str(pid)], stderr=subprocess.DEVNULL).returncode, 0,
                            "the earlier tool still runs")
        calls = self.calls.read_text()
        self.assertLess(calls.index("wineserver -k"), calls.index("Create_Installer_"))

    def test_other_products_are_kept_not_installed(self):
        # measured: the Inventor deployment also built a Nastran image, under
        # C:\\users\\Default\\Downloads
        self.mode.write_text("two")
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.work / "image" / "manifest" / "app.inventor.xml").is_file())
        other = self.work / "other-images" / "Autodesk Inventor Nastran 2027 - (EN)"
        self.assertTrue((other / "manifest" / "app.nastran.xml").is_file())
        self.assertIn("also built: Autodesk Inventor Nastran 2027 - (EN)", r.stderr)
        self.assertFalse((self.work / "incomplete").exists())

    def test_errors_are_shown_without_urls(self):
        self.mode.write_text("fail")
        r = self.make()
        self.assertEqual(r.returncode, 1)
        self.assertIn("Download failed: <url>", r.stderr)
        self.assertNotIn("token=", r.stderr)

    def test_success_line_but_a_package_missing(self):
        self.mode.write_text("nopkg")
        r = self.make()
        self.assertEqual(r.returncode, 1)
        self.assertIn("no complete image with manifest/app.inventor.xml appeared", r.stderr)
        self.assertFalse((self.work / ".complete").exists())

    def test_one_run_at_a_time(self):
        self.work.mkdir(parents=True)
        holder = subprocess.Popen(["flock", str(self.work / ".lock"), "sleep", "30"])
        self.addCleanup(holder.wait)
        self.addCleanup(holder.kill)
        for _ in range(50):
            if subprocess.run(["flock", "-n", str(self.work / ".lock"), "true"]).returncode != 0:
                break
            __import__("time").sleep(0.1)
        r = self.make()
        self.assertEqual(r.returncode, 1)
        self.assertIn("another run is making this image", r.stderr)


class AddOns(unittest.TestCase):
    """Vault's Create Installer (code PLC0000006, measured 2026-12-05): an
    add-on into Inventor's prefix, its image manifest/app.vbc.xml."""
    setUp = CreateInstaller.setUp
    env = CreateInstaller.env
    ci = CreateInstaller.ci
    make = CreateInstaller.make

    def test_classify_by_code_and_profile(self):
        def classify(name):
            r = self.ci("classify", name)
            return r.returncode, r.stdout.strip().split("\t")
        self.assertEqual(classify("Create_Installer_INVPROSA_2027_2_English_WIN64.exe"),
                         (0, ["product", "inventor", "inventor", "2027", "Autodesk Inventor"]))
        self.assertEqual(classify("Create_Installer_PLC0000006_2027_1_English_WIN64.exe"),
                         (0, ["add_on", "inventor", "vbc", "2027", "Autodesk Vault Basic client"]))
        # AutoCAD's code is known since its profile names it (2026-12-05);
        # install.sh still refuses it (test_profile_install)
        self.assertEqual(classify("Create_Installer_ACD_2027_1_1_English_WIN64.exe"),
                         (0, ["product", "autocad", "acad.{lang}", "2027", "Autodesk AutoCAD"]))
        self.assertEqual(classify("Create_Installer_XYZ_2027_English_WIN64.exe")[0], 1)
        self.assertEqual(classify("Inventor_2027.2_Update.exe")[0], 1)

    def test_vault_image_is_taken_by_its_app(self):
        self.exe = self.home / "Downloads" / "Create_Installer_PLC0000006_2027_1_English_WIN64.exe"
        self.exe.write_text("ci")
        self.work = self.root / "cache" / "vault"
        self.mode.write_text("vault")
        r = self.make()
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertTrue((self.work / "image" / "manifest" / "app.vbc.xml").is_file())


class ReleaseAndDisk(unittest.TestCase):
    def test_release_from_the_name(self):
        sys.path.insert(0, str(LIB))
        import odis
        import requirements
        self.assertEqual(odis.release_of("Create_Installer_INVPROSA_2027_2_English_WIN64.exe"), "2027")
        self.assertEqual(odis.release_of("Create_Installer_INVETO_2026_English_WIN64.exe"), "2026")
        self.assertIsNone(odis.release_of("Create_Installer_ACD_2027_1_1_English_WIN64.exe"))
        self.assertEqual(odis.release_of("Inventor_Professional_2027_English_Win_64bit_db_002_002.7z"), "2027")
        # download cache and image at the same time: twice the media
        req = requirements.load()
        self.assertEqual(requirements.needs(req, create_installer=True)["cache"], 2 * req["REQ_MEDIA_GB"])
        self.assertEqual(requirements.needs(req)["cache"], req["REQ_MEDIA_GB"])


class InstallShWiring(unittest.TestCase):
    def test_install_sh_hands_create_installers_to_the_module(self):
        text = (ROOT / "scripts" / "install.sh").read_text()
        self.assertIn('is_create_installer() { python3 -I "$COMMON_DIR/create_installer.py" is "$1"; }', text)
        self.assertIn('python3 -I "$COMMON_DIR/create_installer.py" make "$f" "$CACHE/$(download_group "$f")"', text)
        # a Create Installer is never unpacked as a download: it holds only
        # the image's manifests, which would look like an image without files
        self.assertIn('if is_create_installer "$f"; then CREATE_INSTALLERS+=("$f"); else EXES+=("$f"); fi', text)
        self.assertIn("Create_Installer_INV[A-Z]*)_20[0-9]{2}", text)
        # add-ons: their own app into Inventor's prefix, after the updates
        self.assertIn('ADDONS+=("$img"', text)
        self.assertIn('install-from-image.py" "$a_img" --prefix "$PREFIX" --app "$a_app"', text)
        self.assertIn("there is no Inventor in $PREFIX yet - install Inventor first", text)
        # an add-on alone is checked before "no download found" (2026-12-05)
        self.assertLess(text.index('[ ${#ADDONS[@]} -gt 0 ] && [ ! -f "$PREFIX/.odis-install-state.json" ]'),
                        text.index("no Autodesk download found in:"))
        self.assertIn("give the prefix that holds it with --prefix", text)

    def test_media_dir_option(self):
        # the home disk is often too small for twice the image's size
        # (maintainer, 2026-12-04: 12 GB left on home during the first run)
        with tempfile.TemporaryDirectory() as home:
            env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
            env.update(HOME=home, USER="tester")
            r = subprocess.run(["bash", str(ROOT / "scripts" / "install.sh"), "--help"], env=env,
                               capture_output=True, text=True, timeout=30)
            self.assertIn("--media-dir DIR", r.stdout)
            r = subprocess.run(["bash", str(ROOT / "scripts" / "install.sh"), "--media-dir"], env=env,
                               capture_output=True, text=True, timeout=30)
            self.assertNotEqual(r.returncode, 0)
            self.assertIn("--media-dir needs a folder", r.stderr)
        text = (ROOT / "scripts" / "install.sh").read_text()
        self.assertIn('CACHE="$(realpath -m "${MEDIA_DIR:-${INV_MEDIA_DIR:-', text)


if __name__ == "__main__":
    unittest.main()

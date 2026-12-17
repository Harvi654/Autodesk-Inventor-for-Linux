"""Updates an install image carries in WF5/ (Autodesk's Create Installer).

A Create Installer image with an update chosen holds the base product and
WF5/Inventor_<release>_Update.exe; install.sh installs that update after the
product unless it was given on the command line too (then once) or
--no-image-updates is set. A fake 7z stands in for 7-Zip; no Autodesk files."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from shell_fixture import fixture_path, shell_script

ROOT = Path(__file__).resolve().parents[1]

# fake 7z: the "archive" names the update version it unpacks to
FAKE_7Z = shell_script("""#!/bin/bash
dest="" arc=""
for a in "$@"; do
    case "$a" in -o*) dest="${a#-o}" ;; x|-y) ;; *) arc="$a" ;; esac
done
echo "$arc" >> "$FAKE_7Z_LOG"
case "$(cat "$arc")" in
    update*) mkdir -p "$dest/upd" &&
             echo '<Bundle xmlns="https://emsfs.autodesk.com/schema/manifest/1/0"/>' > "$dest/upd/setup.xml" ;;
    *) echo "ERROR: $arc : Can not open the file as archive"; exit 2 ;;
esac
""")


class ImageUpdates(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-image-updates-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "7z").write_text(FAKE_7Z)
        (self.bin / "7z").chmod(0o755)
        self.cache = self.root / "cache"
        self.log = self.root / "7z.log"
        self.image = self.root / "images" / "inventor-2027"
        (self.image / "manifest").mkdir(parents=True)
        (self.image / "manifest" / "app.inventor.xml").write_text("<x/>")
        (self.image / "WF5").mkdir()

    def wf5(self, name, content="update"):
        f = self.image / "WF5" / name
        f.write_text(content)
        return f

    def run_sh(self, script, *args):
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=str(self.root), USER="tester", PATH=fixture_path(self.bin), FAKE_7Z_LOG=str(self.log),
                   CACHE=str(self.cache), REQ_MEDIA_GB="11")
        r = subprocess.run(["bash", "-c", 'set -Eeuo pipefail; source scripts/lib/common.sh >/dev/null 2>&1; '
                            'source scripts/lib/media.sh; declare -A DLGROUPS=(); UPDATES=(); ' + script,
                            "test"] + [str(a) for a in args],
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.split("\n")[:-1], r.stderr

    def test_finds_the_updates_oldest_first(self):
        self.wf5("Inventor_2027.10_Update.exe")
        self.wf5("Inventor_2027.2_Update.exe")
        self.wf5("readme.txt", "text")
        (self.image / "x86" / "Licensing").mkdir(parents=True)
        (self.image / "x86" / "Licensing" / "AdskLicensingUpdateSupport.exe").write_text("not ours")
        (self.image / "x86" / "Licensing" / "Inventor_2027.3_Update.exe").write_text("too deep")
        out, _ = self.run_sh('image_updates "$1"', self.image)
        self.assertEqual([Path(p).name for p in out],
                         ["Inventor_2027.2_Update.exe", "Inventor_2027.10_Update.exe"])

    def test_the_update_folder_has_no_fixed_name(self):
        # the same Create Installer gave WF5/ twice and GWB/ once (2026-12-05)
        (self.image / "WF5").rmdir()
        (self.image / "GWB").mkdir()
        (self.image / "GWB" / "Inventor_2027.2_Update.exe").write_text("update")
        out, _ = self.run_sh('image_updates "$1"', self.image)
        self.assertEqual(out, [str(self.image / "GWB" / "Inventor_2027.2_Update.exe")])

    def test_image_without_wf5_has_none(self):
        (self.image / "WF5").rmdir()
        out, err = self.run_sh('image_updates_to_add "$1"', self.image)
        self.assertEqual(out, [])
        self.assertEqual(err, "")
        # install.sh runs with set -E and an ERR trap: a missing WF5/ must not
        # end as "installation stopped at line 31: sort -V" (VM test, 2026-12-05)
        out, err = self.run_sh('trap \'echo "ERR at $LINENO" >&2\' ERR; set -E; '
                               'mapfile -t U < <(image_updates "$1"); echo "${#U[@]}"', self.image)
        self.assertEqual(out, ["0"])
        self.assertNotIn("ERR at", err)

    def test_update_in_the_image_is_unpacked_and_added(self):
        self.wf5("Inventor_2027.2_Update.exe")
        out, err = self.run_sh('image_updates_to_add "$1"', self.image)
        self.assertEqual(out, [str(self.cache / "Inventor_2027.2_Update" / "upd")])
        self.assertIn("update in the image: WF5/Inventor_2027.2_Update.exe", err)

    def test_update_given_as_download_is_not_added_twice(self):
        self.wf5("Inventor_2027.2_Update.exe")
        out, _ = self.run_sh('DLGROUPS[Inventor_2027.2_Update]=x; image_updates_to_add "$1"', self.image)
        self.assertEqual(out, [])
        self.assertFalse(self.log.exists(), "the image's copy was unpacked although it was given")

    def test_update_given_as_unpacked_folder_is_not_added_twice(self):
        self.wf5("Inventor_2027.2_Update.exe")
        given = self.cache / "Inventor_2027.2_Update" / "upd"
        out, _ = self.run_sh('UPDATES=("$2"); image_updates_to_add "$1"', self.image, given)
        self.assertEqual(out, [])

    def test_file_that_is_no_update_is_skipped_with_a_warning(self):
        self.wf5("Inventor_2027.2_Update.exe", "broken")
        out, err = self.run_sh('image_updates_to_add "$1"', self.image)
        self.assertEqual(out, [])
        self.assertIn("skipped (not an update of Inventor): WF5/Inventor_2027.2_Update.exe", err)

    def test_install_sh_puts_image_updates_first_and_has_the_option(self):
        text = (ROOT / "scripts" / "install.sh").read_text()
        self.assertIn('UPDATES=("${IMAGE_UPDATES[@]}" "${UPDATES[@]}")', text)
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=str(self.root), USER="tester")
        r = subprocess.run(["bash", str(ROOT / "scripts" / "install.sh"), "--help"],
                           env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("--no-image-updates", r.stdout)
        self.assertIn("A log of everything", r.stdout)


class StepNumbers(unittest.TestCase):
    """finish-install.sh prints [1/13], the base migration the rest: the
    child process goes on from the caller's count (once printed [1/13] twice)."""

    def test_migration_step_goes_on_from_the_caller(self):
        with tempfile.TemporaryDirectory(prefix="inventor-steps-") as tmp:
            mig = Path(tmp) / "9999-steps.sh"
            mig.write_text('MIG_DESC="steps"\nmig_apply() { step "two"; step "three"; }\n')
            env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
            env.update(HOME=tmp, USER="tester", INV_PREFIX=str(Path(tmp) / "prefix"), INV_YEAR="2027")
            r = subprocess.run(["bash", "-c", 'source scripts/lib/common.sh; source scripts/lib/migrations.sh; '
                                '_STEPS=13; step "one"; mig_exec "$1" mig_apply', "test", str(mig)],
                               cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual([l for l in r.stdout.splitlines() if l.startswith("[")],
                             ["[1/13] one", "[2/13] two", "[3/13] three"])


if __name__ == "__main__":
    unittest.main()

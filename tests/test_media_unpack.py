"""Unpacking Autodesk downloads into the media cache (issue #47).

A fake 7z stands in for 7-Zip: the "archives" are small text files that
say what the real one would unpack to. No Autodesk files."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from shell_fixture import fixture_path, shell_script

ROOT = Path(__file__).resolve().parents[1]
GROUP = "Inventor_Professional_2027_English_Win_64bit_db"

FAKE_7Z = shell_script("""#!/bin/bash
# fake 7z: x -y -o<dest> <archive>
dest="" arc=""
for a in "$@"; do
    case "$a" in -o*) dest="${a#-o}" ;; x|-y) ;; *) arc="$a" ;; esac
done
echo "$arc" >> "$FAKE_7Z_LOG"
case "$(cat "$arc")" in
    image) mkdir -p "$dest/image/manifest" && echo '<x/>' > "$dest/image/manifest/app.inventor.xml" ;;
    stub)  mkdir -p "$dest" && echo stub > "$dest/setup-stub.txt" ;;
    bad)   echo "ERROR: $arc : Unsupported Method"; exit 2 ;;
    *)     echo "ERROR: $arc : Can not open the file as archive"; exit 2 ;;
esac
""")


class Unpack(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-media-")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.bin = self.root / "bin"
        self.bin.mkdir()
        (self.bin / "7z").write_text(FAKE_7Z)
        (self.bin / "7z").chmod(0o755)
        self.dl = self.root / "Documents" / "Inventor"
        self.dl.mkdir(parents=True)
        self.cache = self.root / "cache"
        self.log = self.root / "7z.log"

    def download(self, exe="stub", data="image"):
        exe_f = self.dl / (GROUP + "_001_002.exe")
        data_f = self.dl / (GROUP + "_002_002.7z")
        exe_f.write_text(exe)
        if data is not None:
            data_f.write_text(data)
        return exe_f, data_f

    def unpack(self, *files):
        env = {k: v for k, v in os.environ.items() if not k.startswith("INV_")}
        env.update(HOME=str(self.root), PATH=fixture_path(self.bin), FAKE_7Z_LOG=str(self.log),
                   CACHE=str(self.cache), REQ_MEDIA_GB="11")
        r = subprocess.run(["bash", "-c", 'source scripts/lib/common.sh >/dev/null 2>&1; '
                            'source scripts/lib/media.sh; unpack "$@"', "unpack"] + [str(f) for f in files],
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip(), r.stderr

    def unpacked(self):
        return self.log.read_text().split() if self.log.exists() else []

    def test_browser_download_unpacks_the_7z(self):
        exe, data = self.download()
        img, _ = self.unpack(exe, data)
        self.assertEqual(img, str(self.cache / GROUP / "image"))
        self.assertEqual(self.unpacked(), [str(data)])
        self.assertTrue((self.cache / GROUP / ".unpacked").exists())

    def test_only_the_exe_given_uses_the_7z_next_to_it(self):
        exe, data = self.download()
        img, _ = self.unpack(exe)
        self.assertEqual(img, str(self.cache / GROUP / "image"))
        self.assertEqual(self.unpacked(), [str(data)])

    def test_good_cache_is_reused(self):
        exe, data = self.download()
        self.unpack(exe, data)
        self.log.unlink()
        img, _ = self.unpack(exe, data)
        self.assertEqual(img, str(self.cache / GROUP / "image"))
        self.assertEqual(self.unpacked(), [])

    def test_same_name_with_changed_timestamp_is_unpacked_again(self):
        exe, data = self.download()
        img, _ = self.unpack(exe, data)
        stale_file = Path(img) / "old-file"
        stale_file.touch()
        st = data.stat()
        os.utime(data, ns=(st.st_atime_ns, st.st_mtime_ns + 1))
        self.assertEqual(self.unpack(exe, data)[0], img)
        self.assertEqual(self.unpacked(), [str(data), str(data)])
        self.assertFalse(stale_file.exists())

    def test_unstamped_cache_with_an_image_is_rebuilt_once(self):
        exe, data = self.download()
        img, _ = self.unpack(exe, data)
        (self.cache / GROUP / ".unpacked").write_text("")
        self.assertEqual(self.unpack(exe, data)[0], img)
        self.assertEqual(self.unpack(exe, data)[0], img)
        self.assertEqual(self.unpacked(), [str(data), str(data)])

    def test_cache_without_image_is_unpacked_again(self):
        # what issue #47 had: a finished unpack of the self-extractor only
        exe, data = self.download()
        stale = self.cache / GROUP
        stale.mkdir(parents=True)
        (stale / "setup-stub.txt").write_text("stub")
        (stale / ".unpacked").write_text("")
        img, err = self.unpack(exe, data)
        self.assertEqual(img, str(self.cache / GROUP / "image"))
        self.assertIn("holds no install image", err)
        self.assertEqual(self.unpacked(), [str(data)])
        self.assertFalse((stale / "setup-stub.txt").exists())

    def test_unpack_without_image_is_not_marked_done(self):
        exe, _ = self.download(exe="stub", data=None)
        img, _ = self.unpack(exe)
        self.assertEqual(img, "")
        self.assertFalse((self.cache / GROUP).exists())

    def test_7z_that_does_not_unpack_is_reported(self):
        exe, data = self.download(data="bad")
        img, err = self.unpack(exe, data)
        self.assertEqual(img, "")
        self.assertIn("7-Zip could not unpack " + data.name, err)
        self.assertIn("Unsupported Method", err)
        self.assertFalse((self.cache / GROUP).exists())

    def test_exe_that_is_not_an_archive_is_quietly_not_ours(self):
        web = self.dl / "Inventor_2027_web_installer.exe"
        web.write_text("web")
        img, err = self.unpack(web)
        self.assertEqual(img, "")
        self.assertNotIn("could not unpack", err)


if __name__ == "__main__":
    unittest.main()

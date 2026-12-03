"""Interrupted state writes, local licensing startup and direct media unpack."""
import json
import os
import socket
import subprocess
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

import image_fixture as fx
from shell_fixture import fixture_path, shell_script


class RobustInstaller(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.prefix = self.root / "prefix"
        self.prefix.mkdir()
        with patch.dict(os.environ):
            self.mod, self.inst = fx.installer(self.root / "image", self.prefix,
                                               self.root / "logs", dry_run=False)

    def test_interrupted_json_writes_preserve_install_and_adix_state(self):
        self.inst.mark_done("prior")
        step = {"name": "archive"}
        self.inst.write_adix_record("archive", step, ["old.dll"])
        state = Path(self.inst.state_file)
        record = Path(self.inst.adix_record_path("archive"))

        def fail_after_partial(data, stream, **kwargs):
            stream.write('{"partial":')
            raise OSError("disk full")

        with patch.object(self.mod.json, "dump", side_effect=fail_after_partial):
            with self.assertRaises(OSError):
                self.inst.mark_done("new")
            with self.assertRaises(OSError):
                self.inst.write_adix_record("archive", step, ["new.dll"])
        self.assertEqual(list(json.loads(state.read_text())), ["prior"])
        self.assertEqual(json.loads(record.read_text())["files"], ["old.dll"])
        self.assertEqual(list(state.parent.glob("*.json.tmp-*")), [])
        self.assertEqual(list(record.parent.glob("*.json.tmp-*")), [])

    def test_migration_state_survives_failed_flush(self):
        state = self.prefix / ".inventor-on-linux/state"
        state.parent.mkdir()
        state.write_text("schema=1\nruntime=previous\n")
        bin_dir = self.root / "bin"
        bin_dir.mkdir()
        sync = bin_dir / "sync"
        sync.write_text(shell_script("#!/bin/sh\nexit 1\n"))
        sync.chmod(0o755)
        env = dict(os.environ, WINEPREFIX=str(self.prefix), PATH=fixture_path(bin_dir))
        result = subprocess.run(
            ["bash", "-c", 'source scripts/lib/migrations.sh; mig_state_set runtime new'],
            cwd=fx.ROOT, env=env, capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(state.read_text(), "schema=1\nruntime=previous\n")
        self.assertEqual(list(state.parent.glob("state.tmp.*")), [])

    def test_inventor_image_keeps_its_root_among_other_product_manifests(self):
        media = self.root / "media"
        inventor = media / "z-inventor" / "image"
        other = media / "a-autocad" / "image"
        fx.write(other, "manifest/app.acad.xml", fx.app_xml("AutoCAD", []))
        fx.write(inventor, "manifest/app.inventor.xml", fx.app_xml("Inventor", []))
        fx.write(media, "a-update/setup.xml", f'<Bundle xmlns="{fx.NS}"/>')
        self.assertEqual(self.mod.odis.find_image(media), str(inventor))
        self.assertEqual(self.mod.odis.find_image(inventor), str(inventor))
        self.assertEqual(self.mod.odis.find_image(other.parent), str(other))

    def test_adoption_reports_failed_state_write(self):
        result = subprocess.run(
            ["bash", "-c", 'source scripts/lib/migrations.sh; '
             'inventor_year_in_prefix() { echo 2027; }; '
             'mig_state_set() { return 1; }; '
             'info() { echo "$*"; }; mig_adopt'],
            cwd=fx.ROOT, env=dict(os.environ, WINEPREFIX=str(self.prefix)),
            capture_output=True, text=True,
        )
        self.assertNotEqual(result.returncode, 0)
        self.assertNotIn("recorded as having", result.stdout)

    def test_direct_unpack_shares_the_stamp_and_reuses_nested_images(self):
        exe = self.root / "update.exe"
        exe.write_text("original")
        dest = self.root / "inventor-on-linux/media/update"
        calls = []

        def extract(argv, **kwargs):
            calls.append(argv)
            fx.write(dest, "deep/inner/setup.xml", f'<Bundle xmlns="{fx.NS}"/>')
            return 0

        with patch.dict(os.environ, XDG_CACHE_HOME=str(self.root)), \
                patch.object(self.mod.shutil, "which", return_value="7z"), \
                patch.object(self.mod.subprocess, "call", side_effect=extract):
            self.assertEqual(self.mod.unpack_exe(str(exe)), str(dest / "deep/inner"))
            self.assertEqual(self.mod.unpack_exe(str(exe)), str(dest / "deep/inner"))
            self.assertEqual((dest / ".unpacked").read_text().strip(),
                             self.mod.odis.media_stamp([exe]))
            self.assertEqual(len(calls), 1)
            fx.write(dest, "old-file", "from the previous unpack")
            st = exe.stat()
            os.utime(exe, ns=(st.st_atime_ns, st.st_mtime_ns + 1))
            self.assertEqual(self.mod.unpack_exe(str(exe)), str(dest / "deep/inner"))
        self.assertFalse((dest / "old-file").exists())
        self.assertEqual(len(calls), 2)

    def test_licensing_wait_reloads_the_service_address(self):
        lib = self.mod.licensing
        data = self.prefix / lib.DATA
        data.parent.mkdir(parents=True)
        data.write_text('{"Addr":')
        try:
            listener = socket.create_server(("127.0.0.1", 0))
        except PermissionError:
            self.skipTest("local sockets are unavailable")
        with listener:
            port = listener.getsockname()[1]
            write = threading.Timer(0.05, lambda: data.write_text(json.dumps({"Addr": f"127.0.0.1:{port}"})))
            write.start()
            self.addCleanup(write.join)
            self.assertIsNotNone(lib.wait_for_service(self.prefix, lambda: True, 2))
            self.assertIsNone(lib.wait_for_service(self.prefix, lambda: False, 2))

    def test_licensing_address_rejects_non_local_or_invalid_values(self):
        lib = self.mod.licensing
        data = self.root / "service.data"
        for addr in ["127.0.0.1:0", "[::1]:65536", "10.0.0.10:1234", "localhost:1234", None]:
            with self.subTest(addr=addr):
                data.write_text(json.dumps({"Addr": addr}))
                self.assertIsNone(lib.service_address(data))
        data.write_text(json.dumps({"Addr": "[::1]:43000"}))
        self.assertEqual(lib.service_address(data), ("::1", 43000))

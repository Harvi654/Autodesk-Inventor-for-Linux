"""Full Windows installer status and package-specific success handling."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import image_fixture as fx


class InstallerExitCodes(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        with patch.dict(os.environ):
            self.mod, self.inst = fx.installer(root / "image", root / "prefix", root / "logs")
        self.inst.a.dry_run = False

    def test_reads_full_status_and_rejects_missing_or_inconsistent_status(self):
        cases = [
            ("3010", 194, 3010),
            ("-1073741819", 5, 0xC0000005),
            ("1638", 102, 1638),
            (None, 0, -1),
            ("3010", 102, -1),
            ("4294967296", 0, -1),
        ]
        for message, linux_code, full_code in cases:
            with self.subTest(message=message):
                def wine(argv, **kwargs):
                    folder = Path(self.inst.unix(argv[-1])).parent
                    self.assertIn("%ERRORLEVEL%", (folder / "install.cmd").read_text())
                    if message is not None:
                        (folder / "status.txt").write_text(message)
                    return Mock(wait=lambda **_: linux_code)

                with patch.object(self.mod.subprocess, "Popen", side_effect=wine):
                    self.assertEqual(self.inst.run_windows_installer(
                        ["wine", "product.exe"], "product.log"), full_code)
                self.assertEqual(list(Path(self.inst.c, "odis-logs").iterdir()), [])

    def test_downgrade_and_reboot_messages_use_full_codes(self):
        step = {"name": "dotnet", "display": ".NET Windows Desktop Runtime 10.0.0",
                "file": "desktop-runtime.exe", "params": "/quiet"}
        for rc, ok, reason in [(1638, True, "newer .NET"), (3010, True, "restart required"),
                               (1641, True, "restart initiated"), (102, False, None),
                               (194, False, None), (105, False, None)]:
            with self.subTest(rc=rc), patch.object(self.inst, "run_windows_installer", return_value=rc), \
                    patch.object(self.inst, "log") as log:
                self.assertEqual(self.inst.do_exe(step, "runtime.log"), ok)
                if reason:
                    self.assertIn(reason, log.call_args.args[0])
        with patch.object(self.inst, "run_windows_installer", return_value=1638):
            self.assertFalse(self.inst.do_exe(dict(step, display="Unrelated EXE"), "other.log"))

    def test_webview2_error_is_accepted_only_for_the_installed_runtime(self):
        step = {"name": "Microsoft Edge WebView2 Runtime Installer", "type": "EXE",
                "display": "Microsoft Edge WebView2 Runtime Installer", "actions": [],
                "file": "x64/MicrosoftEdgeWebView2RuntimeInstallerX64.exe", "params": "/silent /install"}
        runtime = Path(self.inst.c, "Program Files (x86)", "Microsoft", "EdgeWebView",
                       "Application", "143.0.3650.66", "msedgewebview2.exe")
        for label, code, package, installed, expected in (
            ("missing runtime", 0x8004090D, step, False, False),
            ("directory instead of executable", 0x8004090D, step, "directory", False),
            ("installed runtime", 0x8004090D, step, True, True),
            ("other exit code", 0x8004090E, step, True, False),
            ("truncated exit code", 13, step, True, False),
            ("other installer", 0x8004090D, dict(step, file="other.exe"), True, False),
        ):
            with self.subTest(label=label), \
                    patch.object(self.inst, "run_windows_installer", return_value=code), \
                    patch.object(self.inst, "log") as log:
                if installed == "directory":
                    runtime.mkdir(parents=True)
                elif installed:
                    runtime.parent.mkdir(parents=True, exist_ok=True)
                    runtime.touch()
                try:
                    self.assertEqual(self.inst._install(package, "runtime.log", None, None), expected)
                    if expected:
                        self.assertIn("OK (0x8004090D): WebView2 runtime already installed (143.0.3650.66)",
                                      log.call_args.args[0])
                    else:
                        self.assertIn("FAILED", log.call_args.args[0])
                finally:
                    if runtime.is_dir():
                        runtime.rmdir()
                    else:
                        runtime.unlink(missing_ok=True)

    @unittest.skipUnless(os.environ.get("INV_TEST_WINDOWS_INSTALLERS"), "needs a real Wine runtime")
    def test_wine_captures_exit_codes_and_preserves_args(self):
        script = Path(self.inst.c, "probe.vbs")
        script.parent.mkdir(parents=True, exist_ok=True)
        script.write_text(
            'If WScript.Arguments.Count <> 6 Then WScript.Quit 17\n'
            'If WScript.Arguments(1) <> "odd & (value)^!" Then WScript.Quit 18\n'
            'If WScript.Arguments(2) <> "%os%" Then WScript.Quit 19\n'
            'If WScript.Arguments(3) <> "C:\\space dir\\" Then WScript.Quit 20\n'
            'If WScript.Arguments(4) <> ChrW(382) Then WScript.Quit 21\n'
            'If WScript.Arguments(5) <> "a""&b" Then WScript.Quit 22\n'
            'WScript.Quit CLng(WScript.Arguments(0))\n',
            encoding="ascii",
        )
        for code in (1638, 1641, 3010, -1073741819):
            with self.subTest(code=code):
                self.assertEqual(self.inst.run_windows_installer(
                    ["wine", "cscript.exe", "//nologo", r"C:\probe.vbs", str(code),
                     "odd & (value)^!", "%os%", "C:\\space dir\\", "ž", 'a"&b'],
                    "probe.log"), code & 0xFFFFFFFF)

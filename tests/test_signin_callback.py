"""The adskidmgr:// sign-in callback (external review 2026-11-29, items 2.1
and 2.2; AutoCAD notes 2026-11-17, finding 2).

A fake wine records what the callback would start; synthetic URLs only."""
from pathlib import Path
import os
import subprocess
import tempfile
import unittest

from shell_fixture import fixture_path, shell_script

ROOT = Path(__file__).resolve().parents[1]

FAKE_WINE = shell_script("""#!/bin/bash
printf '%s|%s\\n' "$0" "$*" >> "$FAKE_WINE_LOG"
""")


class Callback(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="inventor-callback-", ignore_cleanup_errors=True)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.home = self.root / "home"
        self.home.mkdir()
        self.runtime = self.root / "run"
        self.runtime.mkdir(mode=0o700)
        self.log = self.root / "wine.log"
        self.system_bin = self.make_wine("system-bin")
        self.session_bin = self.make_wine("session-runtime/bin")
        self.prefix = self.root / "prefix"
        (self.prefix / "drive_c").mkdir(parents=True)

    def make_wine(self, rel):
        d = self.root / rel
        d.mkdir(parents=True)
        for name in ("wine", "wineserver"):
            (d / name).write_text(FAKE_WINE)
            (d / name).chmod(0o755)
        return d

    def env(self, runtime=True):
        env = {k: v for k, v in os.environ.items() if not k.startswith(("INV_", "WINE", "XDG_"))}
        env.update(HOME=str(self.home), PATH=fixture_path(self.system_bin), FAKE_WINE_LOG=str(self.log),
                   INV_WINE_HOME=str(self.root / "no-winum"), INV_LOGDIR=str(self.root / "logs"))
        if runtime:
            env["XDG_RUNTIME_DIR"] = str(self.runtime)
        return env

    def write_session(self, env):
        r = subprocess.run(["bash", "-c", '. scripts/lib/active-session.sh; '
                            'inv_write_active_session "$1" "$2"; inv_active_session_file', "w",
                            str(self.prefix), str(self.session_bin)],
                           cwd=str(ROOT), env=env, capture_output=True, text=True, timeout=30)
        self.assertEqual(r.returncode, 0, r.stderr)
        return Path(r.stdout.strip())

    def callback(self, url, env):
        return subprocess.run(["bash", str(ROOT / "scripts" / "adskidmgr-callback.sh"), url],
                              env=env, capture_output=True, text=True, timeout=30)

    def started(self, expect=True):
        # the callback starts wine in the background: wait for it (a loaded
        # machine can take seconds), or a short while when nothing is expected
        import time
        deadline = time.time() + (30 if expect else 1)
        while time.time() < deadline:
            if self.log.exists() and self.log.read_text().endswith("\n"):
                time.sleep(0.2)   # let the background job finish writing
                return self.log.read_text().splitlines()
            time.sleep(0.05)
        return []

    def test_valid_url_reaches_the_sessions_wine_and_prefix(self):
        env = self.env()
        f = self.write_session(env)
        self.assertEqual(f, self.runtime / "inventor-on-linux.prefix")
        url = "adskidmgr://login?code=AbC-123_x.y~z%2F&state=42"
        r = self.callback(url, env)
        self.assertEqual(r.returncode, 0, r.stderr)
        lines = self.started()
        self.assertEqual(len(lines), 1, lines)
        exe, args = lines[0].split("|", 1)
        self.assertEqual(Path(exe).parent, self.session_bin)
        self.assertTrue(args.endswith(url), args)
        cb_log = (self.root / "logs" / "adskidmgr-callback.log").read_text()
        self.assertNotIn("AbC-123", cb_log)   # the code is never logged

    def test_malformed_urls_are_refused(self):
        env = self.env()
        self.write_session(env)
        for url in ("https://example.invalid/?code=1", "adskidmgr://x\ny", "adskidmgr://x\ty\x01",
                    "adskidmgr://" + "a" * 9000, "--help", ""):
            with self.subTest(url=url[:40]):
                r = self.callback(url, env)
                self.assertEqual(r.returncode, 1)
        self.assertEqual(self.started(expect=False), [])

    def test_real_world_forms_are_accepted(self):
        # the first check (URL characters only, lower-case adskidmgr://)
        # refused real sign-in callbacks (#53); these all reach Wine
        env = self.env()
        self.write_session(env)
        urls = ("ADSKIDMGR://login?code=1", "adskidmgr:/login?code=1", "adskidmgr:login?a=[1]&b={2}|^`",
                "adskidmgr://login?state=a b&x='\"y\"'")
        for url in urls:
            r = self.callback(url, env)
            self.assertEqual(r.returncode, 0, (url, r.stderr))
        import time
        deadline = time.time() + 30
        while time.time() < deadline and len(self.started()) < len(urls):
            time.sleep(0.1)
        self.assertEqual(len(self.started()), len(urls))

    def test_refusal_says_why_without_the_url(self):
        env = self.env()
        self.write_session(env)
        self.callback("https://example.invalid/?code=SECRET123", env)
        self.callback("adskidmgr://x?code=SECRET123\n", env)
        log = (self.root / "logs" / "adskidmgr-callback.log").read_text()
        self.assertIn("scheme 'https' is not adskidmgr", log)
        self.assertIn("control characters", log)
        self.assertNotIn("SECRET123", log)

    def test_no_runtime_dir_uses_the_cache_not_tmp(self):
        env = self.env(runtime=False)
        f = self.write_session(env)
        self.assertEqual(f, self.home / ".cache" / "inventor-on-linux" / "active-session")
        self.assertNotEqual(f.parent, Path("/tmp"))
        r = self.callback("adskidmgr://login?code=1", env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(Path(self.started()[0].split("|", 1)[0]).parent, self.session_bin)

    def test_old_one_line_file_still_works(self):
        env = self.env()
        (self.runtime / "inventor-on-linux.prefix").write_text(str(self.prefix) + "\n")
        r = self.callback("adskidmgr://login?code=1", env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertEqual(Path(self.started()[0].split("|", 1)[0]).parent, self.system_bin)


if __name__ == "__main__":
    unittest.main()

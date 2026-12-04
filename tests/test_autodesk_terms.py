"""Autodesk's terms before installing (scripts/lib/autodesk-terms.sh, install.sh, the GUI)."""

import fcntl
import os
import pty
import select
import termios
import re
import subprocess
import tempfile
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LIB = os.path.join(ROOT, "scripts", "lib", "autodesk-terms.sh")
INSTALL = os.path.join(ROOT, "scripts", "install.sh")
GUI = os.path.join(ROOT, "scripts", "gui", "installer.py")

STUBS = 'info(){ echo "INFO $*"; }; ok(){ echo "OK $*"; }; err(){ echo "ERR $*" >&2; }; '


def gate(prefix, accepted, env_extra=None, tty_input=None):
    """Run autodesk_terms_gate; with tty_input, stdin is a terminal that types it."""
    script = STUBS + '. "$1"; autodesk_terms_gate "$2" "$3"'
    env = {k: v for k, v in os.environ.items() if k != "INV_NONINTERACTIVE"}
    env.update(env_extra or {})
    args = ["bash", "-c", script, "bash", LIB, prefix, accepted]
    if tty_input is None:
        return subprocess.run(args, env=env, stdin=subprocess.DEVNULL, capture_output=True, text=True)
    master, slave = pty.openpty()
    try:
        proc = subprocess.Popen(args, env=env, stdin=slave, stdout=subprocess.PIPE,
                                stderr=subprocess.PIPE, text=True)
        os.write(master, tty_input.encode())
        out, errout = proc.communicate(timeout=20)
        return subprocess.CompletedProcess(args, proc.returncode, out, errout)
    finally:
        os.close(master)
        os.close(slave)


class TermsGate(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.prefix = os.path.join(self.tmp.name, "prefix")
        self.record = os.path.join(self.prefix, ".inventor-on-linux", "autodesk-terms")

    def tearDown(self):
        self.tmp.cleanup()

    def test_option_accepts_and_records(self):
        r = gate(self.prefix, "1")
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("terms-of-use/en/general-terms", r.stdout)
        with open(self.record) as f:
            rec = f.read()
        self.assertRegex(rec, r"(?m)^date=\d{4}-\d\d-\d\dT")
        self.assertIn("url=https://www.autodesk.com/company/terms-of-use/en/general-terms", rec)
        self.assertIn("how=option", rec)
        self.assertFalse(os.path.exists(self.record + ".tmp"))

    def test_no_terminal_stops_without_record(self):
        r = gate(self.prefix, "0")
        self.assertNotEqual(r.returncode, 0)
        self.assertIn("--accept-autodesk-terms", r.stderr)
        self.assertFalse(os.path.exists(self.record))

    def test_noninteractive_stops_even_with_terminal(self):
        r = gate(self.prefix, "0", {"INV_NONINTERACTIVE": "1"}, tty_input="yes\n")
        self.assertNotEqual(r.returncode, 0)
        self.assertFalse(os.path.exists(self.record))

    def test_prompt_yes_accepts(self):
        r = gate(self.prefix, "0", tty_input="yes\n")
        self.assertEqual(r.returncode, 0, r.stderr)
        with open(self.record) as f:
            self.assertIn("how=prompt", f.read())

    def test_prompt_other_answer_stops(self):
        for answer in ("no\n", "y\n", "\n"):
            r = gate(self.prefix, "0", tty_input=answer)
            self.assertNotEqual(r.returncode, 0, answer)
            self.assertFalse(os.path.exists(self.record), answer)

    def test_accepted_once_per_prefix(self):
        self.assertEqual(gate(self.prefix, "1").returncode, 0)
        r = gate(self.prefix, "0")   # no terminal, no option: the record is enough
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("accepted for this prefix", r.stdout)


    def test_question_reaches_the_terminal_when_output_is_piped(self):
        # install.sh's output runs through tee (and the user's grep): the
        # question must show on the terminal itself, not only in the pipe.
        master, slave = pty.openpty()

        def own_terminal():
            os.setsid()
            fcntl.ioctl(slave, termios.TIOCSCTTY, 0)

        script = STUBS + '. "$1"; autodesk_terms_gate "$2" "$3"'
        env = {k: v for k, v in os.environ.items() if k != "INV_NONINTERACTIVE"}
        try:
            proc = subprocess.Popen(["bash", "-c", script, "bash", LIB, self.prefix, "0"], env=env,
                                    stdin=slave, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                    text=True, preexec_fn=own_terminal)
            seen = b""
            while b"press Enter" not in seen:
                ready, _, _ = select.select([master], [], [], 20)
                self.assertTrue(ready, "no question on the terminal: %r" % seen)
                seen += os.read(master, 4096)
            os.write(master, b"yes\n")
            out, errout = proc.communicate(timeout=20)
        finally:
            os.close(master)
            os.close(slave)
        self.assertEqual(proc.returncode, 0, errout)
        text = seen.decode()
        self.assertIn("terms-of-use/en/general-terms", text)
        self.assertIn("Do you agree to these terms?", text)
        self.assertIn("Type yes and press Enter", text)
        self.assertNotIn("press Enter", out)
        self.assertIn("accepted - recorded", out)


class Wiring(unittest.TestCase):
    def test_install_sh_asks_before_anything_is_installed(self):
        with open(INSTALL) as f:
            src = f.read()
        self.assertIn("--accept-autodesk-terms) ACCEPT_TERMS=1", src)
        gate_at = src.index('autodesk_terms_gate "$PREFIX" "$ACCEPT_TERMS"')
        for later in ('sudo -v', 'step "System packages..."', 'step "Wine (winum)..."'):
            self.assertLess(gate_at, src.index(later), later)

    def test_gui_passes_the_option_only_when_ticked(self):
        with open(GUI) as f:
            src = f.read()
        self.assertRegex(src, r'if self\.terms_check\.get_active\(\):\s+args\.append\("--accept-autodesk-terms"\)')
        self.assertIn("self.summary_ok and self.terms_check.get_active()", src)

    def test_one_url_for_shell_and_gui(self):
        with open(LIB) as f:
            url = re.search(r'^AUTODESK_TERMS_URL="([^"]+)"', f.read(), re.M).group(1)
        out = subprocess.run(["python3", "-c", "import sys; sys.path.insert(0, sys.argv[1]);"
                              "src=open(sys.argv[2]).read(); ns={}; exec(src[src.index('def terms_url'):"
                              "src.index('TERMS_URL = terms_url()')], {'os': __import__('os'), "
                              "'SCRIPTS': sys.argv[1]}, ns); print(ns['terms_url']())",
                              os.path.join(ROOT, "scripts"), GUI], capture_output=True, text=True)
        self.assertEqual(out.stdout.strip(), url, out.stderr)


if __name__ == "__main__":
    unittest.main()
